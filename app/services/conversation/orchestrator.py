#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每轮对话编排：用户说话 → 抽取 → 合并画像 → 回复 → 策略执行 → 存会话

关键设计（每条背后都是实测教训）：
  - **生成回复**与**抽取画像**是两次独立调用。
    实测教训：合成一次调用时，多轮历史会让模型「学样」回自然语言，
    忽略 JSON 格式要求（即使是 glm-4-flash 开了 response_format）。
  - **画像合并在回复生成之前**（BUG-11）：否则回复上下文、强制补调
    参数、兜底回复、数据边界检查读到的都是上一轮画像。
  - **current_itinerary** 让 AI「看得见」右侧行程，用户说「最后那个太远」
    时它知道指哪。
  - **user_id**：为空 = 匿名（会话只存内存，刷新即丢）
"""
import json
import logging
import sqlite3
import uuid
from datetime import datetime
from typing import Optional

from app.services import cities
from app.services.conversation.correction_guard import (
    guard_filtered_profile, resolve_profile_priority,
)
from wtt_core.profile import PROFILE_FIELDS
from app.services.conversation.models import Conversation
from app.services.conversation.profile import (
    _all_user_text,
    _clean_field_value,
    _has_evidence,
    _FIELD_EVIDENCE,
    _is_ready,
    _merge_profile,
    _extract_companion_from_text,
)
from app.services.conversation.prompts import (
    _build_extract_messages,
    _build_reply_messages,
)
from app.services.conversation.guidance import (
    build_guidance_decision,
    enforce_guidance,
    mark_origin_asked,
    map_time_basis_to_storage,
    map_time_basis_from_storage,
)
from app.services.conversation.itinerary_state import (
    ItineraryState,
    MODE_NON_TASK,
    MODE_TASK,
)
from app.services.conversation.policies import (
    MODE_JUDGMENT_PROFILE_KEYS,
    _append_mode_judgment_instruction,
    _clean_reply,
    _decide_mode,
    _enforce_non_task_reply,
    _fallback_reply,
    _is_generate_intent,
    _is_current_profile_request,
    _is_supported_destination,
    _parse_mode_judgment,
    _sanitize_tool_calls,
    _turn_action_result,
)
from app.services.conversation.store import load_session, save_session
from app.services.llm import LLM
from app.services.tools import get_tools


def chat(session_id: Optional[str], user_text: str,
         llm: Optional[LLM] = None,
         current_itinerary: dict = None,
         user_id: str = None,
         region_agent: Optional[object] = None,
         strategy_mode: Optional[str] = None) -> Conversation:
    """处理一轮对话：用户说话 → AI 回复 + 更新画像 + 可能的工具调用

    `region_agent`：本轮的文旅局智能体（已由调用方按地区找好）。
      传了才会尝试接管 —— 编排层不查库，查库是 routers/chat.py 的事。
      接管判定见 `_try_delegate()`：本地引擎有事要干时不接管。

    `strategy_mode`：服务端策略开关（契约 C1），只允许内部调用方传入：
      - None（默认）：回读 config.GUIDANCE_STRATEGY；
      - "baseline"：强制保持改造前行为；
      - "guided"：启用引导策略 —— 画像合并与 ready 判定后确定性生成
        GuidanceDecision（写内部 conv.guidance），回复 prompt 追加策略指令，
        并对未接管的本地回复执行确定性硬策略兜底；全程不新增模型调用。
      其他值抛 ValueError；公开 router 不接受客户端 strategy 参数。
    """
    llm = llm or LLM()

    # 0. 策略模式判定（先于任何 LLM 调用 / 会话操作）
    from app.core.config import GUIDANCE_STRATEGY
    mode = (strategy_mode if strategy_mode is not None
            else GUIDANCE_STRATEGY)
    if mode not in ("baseline", "guided"):
        raise ValueError(f"未知策略模式: {mode!r}（只接受 baseline / guided / None）")
    # baseline：完全保持改造前编排行为，不产生 GuidanceDecision（C2）；
    # guided：决策在画像合并与 ready 判定后构建（见第 5.5 步）。
    guided = mode == "guided"

    # 1. 取或建会话
    conv = load_session(session_id, user_id) if session_id else None
    if conv is None:
        conv = Conversation(
            session_id=uuid.uuid4().hex[:12],
            created_at=datetime.now().isoformat(),
        )
    if not conv.created_at:
        conv.created_at = datetime.now().isoformat()

    # 2. 追加用户消息
    conv.messages.append({"role": "user", "content": user_text})
    conv.turn += 1

    # 3. 抽取画像（独立调用，强制 JSON）
    # ⚠️ 013 FR-004：模式判断随同一次抽取调用一起要（复用抽取调用，
    #    不新增第三次模型调用 —— 宪法 II「画像抽取 + 回复生成两次独立调用」）。
    new_profile = {}
    extract_error = None
    model_mode = None
    model_confidence = None
    _judged = True  # 抽取异常不是旧协议缺字段，仍走安全兜底。
    try:
        extracted = llm.json_chat(
            _append_mode_judgment_instruction(_build_extract_messages(conv)),
            temperature=0.0)
        if isinstance(extracted, dict):
            new_profile = extracted
            model_mode, model_confidence, _judged = _parse_mode_judgment(extracted)
        else:
            extract_error = f"抽取返回非 dict: {type(extracted).__name__}"
    except Exception as e:
        extract_error = f"{type(e).__name__}: {e}"

    # 3.5 模式决策（013 FR-004/FR-005）：用户显式指令 > 模型判断（达置信阈值）
    #     > 低置信兜底非任务式。纯确定性规则，零模型调用。
    from app.core import config as _config
    turn_mode, mode_source, enforce_non_task = _decide_mode(
        user_text, model_mode, model_confidence,
        enabled=getattr(_config, "MODE_JUDGMENT_ENABLED", True),
        explicit_override=getattr(_config, "MODE_JUDGMENT_EXPLICIT_OVERRIDE", True),
        threshold=getattr(_config, "MODE_JUDGMENT_CONFIDENCE_THRESHOLD", 0.6),
        fallback_mode=getattr(_config, "MODE_JUDGMENT_FALLBACK_MODE", MODE_NON_TASK),
        judgment_present=_judged,
    )

    # 4. 合并画像（先做证据校验，拦掉模型瞎补的字段）
    # ⚠️ BUG-11 修复：合并必须发生在回复生成之前 —— 否则回复上下文、
    #    强制补调参数、兜底回复、数据边界检查读到的都是上一轮画像，
    #    用户本轮刚说的话对它们全部不可见（与 v0.6 数据边界时序问题同族）。
    # ⚠️ T-U3D 挂账③：`_all_user_text` 写入的单步上下文必须**紧接着**被
    #    `_merge_profile` 消费一次（绑定 profile 对象 id，消费即失效）。
    #    中间插入任何步骤都会让它过期 —— 因此这里显式把本轮 user_text
    #    传给 `_merge_profile`，不再依赖那条隐式单步上下文。
    user_text_all = _all_user_text(conv)
    filtered = {}
    for k, v in (new_profile or {}).items():
        # 013 FR-004：模式判断键不是画像字段，合并前剥离，绝不进用户画像
        if k in MODE_JUDGMENT_PROFILE_KEYS:
            continue
        if k in _FIELD_EVIDENCE and not _has_evidence(k, user_text_all):
            continue          # 用户没说，拒绝这个字段
        # 清洗：占位词（「未知」「不确定」「无」…）不该进画像
        if isinstance(v, str):
            v = _clean_field_value(v)
            if not v:
                continue
        elif isinstance(v, list):
            v = [x for x in (_clean_field_value(i) for i in v) if x]
            if not v:
                continue
        filtered[k] = v
    # FIX-B2：服务端确定性守卫（墓碑旧值 + origin 出发地证据），
    # 仅过滤 new_profile，发生在证据过滤之后、_merge_profile 之前，
    # 保持两次独立模型调用与「画像先合并再回复」时序不变。
    explicit_requests = {
        key: value for key, value in filtered.items()
        if key in PROFILE_FIELDS and key != "origin"
        and all(_is_current_profile_request(key, item, user_text)
               for item in (value if isinstance(value, list) else [value]))
    }
    filtered = guard_filtered_profile(
        conv, filtered, user_text, user_text_all)
    # 当下明确肯定要求高于旧会话锚点；仍经后续 _merge_profile 值域校验。
    filtered.update(explicit_requests)
    merged_profile = _merge_profile(conv.profile, filtered, user_text)
    # R5a：模型抽取只作最低级候选；只有用户本轮明确重提的值才能升为当下要求。
    memory_svc = None
    confirmed = {}
    if user_id:
        try:
            from app.services import long_term_memory as memory_svc
            confirmed = {item["field"]: item["value"]
                         for item in memory_svc.list_memories(user_id)}
        except (sqlite3.Error, OSError, ImportError) as error:
            _memory_dependency_error("list_memories", error)
    anchors = conv.profile.get("_strong_intent") or {}
    session_intents = [
        {"field": key, "value": conv.profile.get(key),
         "timestamp": entry.get("timestamp")}
        for key, entry in anchors.items() if isinstance(entry, dict)
    ] if isinstance(anchors, dict) else []
    current = {key: value for key, value in merged_profile.items()
               if key in PROFILE_FIELDS
               and all(_is_current_profile_request(key, item, user_text)
                       for item in (value if isinstance(value, list) else [value]))}
    # 爸妈/家人等原话先经已有确定性值域/敏感校验，不能要求用户说规范枚举。
    explicit_companion = _extract_companion_from_text(user_text)
    if (explicit_companion and "companions" not in filtered
            and _is_current_profile_request("companions", explicit_companion, user_text)):
        current["companions"] = explicit_companion
    resolved = resolve_profile_priority(
        current=current, session_intents=session_intents,
        confirmed=confirmed, candidates=merged_profile)
    # clear 不能经 _merge_profile 的空值跳过而复活；优先级结果直接替换公开字段。
    conv.profile = {key: value for key, value in merged_profile.items()
                    if key not in PROFILE_FIELDS}
    conv.profile.update(resolved)

    if extract_error:
        conv.profile["_extract_error"] = extract_error
    # 记录轮数（供 ready 判据用；不对外暴露）
    conv.profile["_turns"] = conv.turn

    # 5. 服务端判据（不信 LLM 自报）
    conv.ready = _is_ready(conv.profile)

    # 5.5 guided 策略决策（FR-001）：画像合并与 ready 判定后确定性计算。
    #     纯本地计算，不新增模型调用；不直接修改画像。
    guidance_decision = None
    if guided:
        guidance_decision = build_guidance_decision(
            profile=conv.profile, turn=conv.turn, user_text=user_text,
            ready=conv.ready, strategy_mode="guided")
        # I3-E：选定按需询问 origin 后立即写 `_origin_asked` 标记。
        #     标记是 `_` 键（public_profile / known_info 均不暴露），随下方
        #     save_session(conv, user_id) 的画像原样序列化落库，下一轮
        #     build_guidance_decision 读到标记即不再追问 origin ——
        #     「询问一次、忽略/拒绝即止」由此跨轮生效。
        #     其他决策分支不写标记；baseline 无决策、天然不触发。
        if (guidance_decision is not None
                and guidance_decision.target_gap == "origin"):
            mark_origin_asked(conv.profile)

    # 5.8 行程表状态注入（013 FR-001）：每轮把当前行程表状态纳入本轮处理。
    #     ItineraryState 是会话内持久对象（匿名仅内存、登录随会话），
    #     本轮的状态转换与 action_result 都由它产出（见第 8 步）。
    current_itinerary = (current_itinerary if current_itinerary is not None
                         else conv.itinerary)
    projected_itinerary = {}
    itinerary_state = _load_itinerary_state(
        conv, user_id, current_itinerary, model_context=projected_itinerary)
    # R5b2 回归修复：_build_reply_messages 会查询 cities.supported_description()
    # （依赖 attractions 表）。临时库/未初始化库缺表时仅对 sqlite 错误做安全降级，
    # 保留会话历史与行程状态；非预期异常继续抛出，不吞掉。
    try:
        reply_messages = _build_reply_messages(
            conv, itinerary=projected_itinerary, guidance=guidance_decision)
    except sqlite3.Error as error:
        _memory_dependency_error("build_reply_messages", error)
        reply_messages = _build_degraded_reply_messages(
            conv, itinerary=projected_itinerary, guidance=guidance_decision)
    reply_messages.insert(1, {"role": "system", "content":
        "本轮行程表权威状态（站点、顺序、城市及用户手动标记）：\n"
        + json.dumps(projected_itinerary, ensure_ascii=False)
        + f"\n本轮模式：{turn_mode}。"
        + ("只自然接话，禁止追问、推荐和行程承诺，不调用工具。"
           if enforce_non_task else
           "动作仅由服务端执行，不得把工具请求当成已执行成功。")})

    # 6. 生成回复（独立调用，带 tools，可能返回 tool_calls）
    # G1：是否提供/放行 web_search —— 延迟/局部导入避免循环依赖，
    #     动态读 config.TAVILY_API_KEY，便于按开关切换。
    from app.services import web_search as web_search_svc
    allow_web_search = web_search_svc.can_use_search()
    # 013 FR-005：仅模型/用户明确非任务式或明确低置信兜底（enforce_non_task）
    # 才限制工具。legacy_missing 仍保持 non_task 模式（不授权行程动作），
    # 但不置 tools=[]、不清空已产生的 web_search / generate_itinerary 工具调用，
    # 由意图白名单（_sanitize_tool_calls）与行程动作授权分别把关。
    non_task = enforce_non_task
    reply = ""
    tool_calls = []
    try:
        msg = llm.chat_raw(
            reply_messages,
            temperature=0.6,
            tools=[] if non_task else get_tools(
                has_itinerary=bool(current_itinerary),
                allow_web_search=allow_web_search),
        )
        reply = (msg.content or "").strip().strip('"').strip("'").strip()
        if getattr(msg, "tool_calls", None):
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                tool_calls.append({
                    "name": tc.function.name,
                    "args": args,
                })
    except Exception as e:
        if not reply:
            reply = f"（回复生成异常：{e}）"

    # 清理：模型有时把工具参数当正文吐出来（流式碎片）
    reply = _clean_reply(reply)

    # 服务端校验 tool_calls（防误触发）
    has_itin = bool(current_itinerary)
    _raw_count = len(tool_calls)
    tool_calls = _sanitize_tool_calls(
        tool_calls, user_text, has_itin, allow_web_search=allow_web_search,
        non_task=non_task)
    # ⚠️ 关键补救：模型本打算调工具（所以没写正文），但服务端把工具拦掉了
    #    → 此刻 reply 和 tool_calls 双空，用户会收到空洞兜底。
    #    正确做法：**重新让模型用文字回答**（去掉 tools 再问一次），
    #    而不是套模板 —— 模板不看用户说了什么，必然答非所问。
    if not reply and not tool_calls and _raw_count > 0 and not non_task:
        try:
            msg2 = llm.chat_raw(
                reply_messages,
                temperature=0.6,
                tools=None,          # ← 不给工具，逼它说话
            )
            reply = _clean_reply((msg2.content or "").strip())
        except Exception:
            pass

    # ⚠️ 数据边界拦截：只有数据覆盖的城市
    # 实测教训：模型会声称「我有上海的数据」并给出北京行程（静默错误）。
    # 光靠 prompt 告知无效，必须服务端硬拦。
    # ⚠️ 画像已在第 4 步合并，conv.profile 里就是本轮最新目的地（含占位词清洗）。
    dest = _clean_field_value(conv.profile.get("destination"))
    blocked = bool(dest) and not _is_supported_destination(dest)

    # ── 文旅局智能体接管（P1 第 2 步）────────────────────────────
    # ⚠️ 先清掉上一轮的接管标记 —— 它是每轮结论，不是会话状态。
    #    不清的话，用户第二轮没提城市时前端还会显示「由北京文旅局回答」，
    #    那是纯泄漏（2026-10-29 实测抓到）。
    conv.profile.pop("_delegated_to", None)
    #
    # 时机在这里是有讲究的：
    #   - 放在 tool_calls 校验之后：本地引擎这轮要排行程时不接管（tool_calls 非空）
    #   - 放在「反向补齐」之前：补齐逻辑只看用户有没有生成意图，与接管无关
    #   - 放在数据边界拦截之前：智能体自己负责说清它的覆盖范围，
    #     不该被本地引擎的「我只有北京数据」话术覆盖掉
    # 授权展示与拒绝结果是每轮输出，不沿用上一轮的弹窗。
    conv.consent_disclosure = None
    delegated = (None if non_task else _try_delegate(
        conv, user_text, reply, tool_calls, blocked, region_agent))
    reply_source = None
    if delegated is not None:
        reply, tool_calls, reply_source = delegated

    # 反向补齐：用户明确要求生成，但模型没调工具 → 强制补上
    # 实测教训：加了 destination 字段后，模型会优先追问「去哪个城市」
    # 而忽略用户明确的「生成行程」指令。光靠 prompt 纠正不可靠。
    # ⚠️ 若目的地不支持，不能补 —— 否则强行生成北京行程给上海需求（静默错误）
    if (not non_task and not tool_calls and not blocked
            and _is_generate_intent(user_text)):
        tool_calls = [{
            "name": "generate_itinerary",
            "args": {"hours": conv.profile.get("hours")} if conv.profile.get("hours") else {},
            "forced": True,
        }]
        if reply and "生成行程" not in reply and "排" not in reply:
            reply = f"好，我先按{cities.city_names()[0]}给你排一条，要换城市随时说。"

    # ⚠️ 数据边界拦截：只有数据覆盖的城市
    if blocked:
        tool_calls = [t for t in tool_calls
                      if t["name"] not in ("generate_itinerary", "web_search")]
        supported = cities.supported_description()
        if not any(c in reply for c in cities.city_names()):
            reply = (f"我目前只有**{supported}**的景点数据，"
                     f"{dest}还查不了。\n\n"
                     f"要不要先看看这几个城市的安排？或者等我们接入{dest}的数据。")

    if not reply:
        # 模型返回 tool_calls 时 content 常为空 —— 不能直接兜底成「能再多说说吗」
        reply = _fallback_reply(tool_calls, conv, non_task=non_task)

    # ── guided 硬策略兜底（FR-003 / FR-005，契约 C3）────────────────
    # 仅对未被机构接管、未被数据边界拦截、无工具调用的本地回复执行；
    # 兜底替换是确定性话术替换，绝不新增模型调用。
    #   - 工具被拦后的无 tools 重问路径：reply 已在本函数重问处产出，
    #     同样走这条兜底 → 全路径同一策略意图（FR-005）。
    #   - 数据边界拦截 / 机构接管 / 工具轮次各有自己的回复语义，不覆盖。
    if (not non_task and guidance_decision is not None and not reply_source
            and not blocked and not tool_calls):
        if not reply:
            reply = guidance_decision.fallback_text
        reply = enforce_guidance(reply, guidance_decision)

    if non_task:
        reply = _enforce_non_task_reply(reply)

    # 013 服务层接缝：真实管线执行由路由负责，本层不得报告虚假成功。
    turn_result = _turn_action_result(
        itinerary_state, user_text=user_text, mode=turn_mode, reply=reply,
        tool_calls=tool_calls,
        context_reason=(f"目的地{dest}暂不支持，未执行行程动作" if blocked else ""))
    if turn_result["action_result"] == "not_executed" and tool_calls:
        reply += "\n" + turn_result["reason"]
    elif turn_result["action_result"] == "not_executed":
        from app.services.conversation.itinerary_state import has_promise
        if has_promise(reply):
            reply += "\n未执行：" + turn_result["reason"]
    conv.mode = turn_mode
    conv.action_result = turn_result["action_result"]
    conv.needs_confirmation = turn_result["needs_confirmation"]
    conv.reason = turn_result["reason"]
    conv.confirmation_prompt = turn_result["confirmation_prompt"]
    turn_result["reply"] = reply
    conv.turn_result = turn_result
    conv.itinerary_state = itinerary_state.to_dict()
    conv.profile["_itinerary_state"] = conv.itinerary_state
    conv.messages.append({"role": "assistant", "content": reply,
                          "mode": turn_mode,
                          "action_result": conv.action_result,
                          "needs_confirmation": conv.needs_confirmation,
                          "reason": conv.reason})
    # 来源跟着消息走，历史会话载入时才能还原「谁答的」
    if reply_source:
        conv.messages[-1]["source"] = reply_source
    conv.tool_calls = tool_calls          # 供上层执行
    # 内部决策记录（C2）：guided 存 JSON 形状，baseline 恒为 None。
    # ⚠️ 只进内部字段，绝不进 to_dict() / 公开 profile。
    conv.guidance = (guidance_decision.to_dict()
                     if guidance_decision is not None else None)
    save_session(conv, user_id)
    # 服务按归属重新读取已保存会话；匿名不触库，默认关闭总闸绝不由编排开启。
    if user_id and memory_svc is not None:
        stage = "auto_write_state"
        try:
            if memory_svc.auto_write_state(user_id)["effective_enabled"]:
                stage = "auto_update_profile_doc"
                memory_svc.auto_update_profile_doc({"id": user_id}, conv.session_id)
        except (sqlite3.Error, OSError, ImportError) as error:
            # 会话已保存，附属写入失败不能重试整轮或丢失正常回复。
            _memory_dependency_error(stage, error)
    return conv


def _build_degraded_reply_messages(conv, itinerary=None, guidance=None):
    """缺表降级时的最小回复消息：不查城市库，保留会话历史与策略指令。"""
    msgs = [{"role": "system", "content": (
        "你是文旅对话助手。当前本地城市数据暂不可用，"
        "不得编造景点/开放时间等信息，按已知条件与用户自然对话。")}]
    if guidance is not None:
        from app.services.conversation.guidance import (
            build_guidance_instructions,
        )
        instructions = build_guidance_instructions(guidance)
        if instructions:
            msgs.append({"role": "system", "content": instructions})
    msgs += list(getattr(conv, "messages", [])[-20:])
    return msgs


def _memory_dependency_error(stage, error):
    """仅记录阶段与异常类型；禁止原话、画像、密钥及异常正文进入诊断。"""
    logging.getLogger(__name__).warning(
        "memory_dependency_error",
        extra={"stage": stage, "error_type": type(error).__name__})


def _project_itinerary_context(state):
    """模型只读业务投影；持久化/归属校验仍使用完整状态，绝不回写投影。

    白名单逐层构造，避免嵌套坐标、所有权、编辑前后值与随机时间戳泄漏。
    历史仅导出按时间优先级解析的当前确认状态与一致性，不导出历史内容/时间。
    """
    import re
    from app.services.conversation.profile import _is_sensitive_text

    def text(value):
        if (not isinstance(value, str) or _is_sensitive_text(value)
                or re.search(r"[-+]?\d{1,3}\.\d{4,}", value)):
            return ""
        return value

    import math
    from app.services.conversation.itinerary_state import STATES, MODES

    def enum(value, choices, default):
        return value if type(value) is str and value in choices else default

    def flag(value):
        return value if type(value) is bool else False

    def records(value):
        return value if type(value) is list else []

    def stops(items, city):
        result = []
        seen = set()
        for stop in records(items):
            if type(stop) is not dict:
                continue
            name, stop_city = text(stop.get("name")), text(stop.get("city"))
            order, duration = stop.get("order"), stop.get("duration_min")
            if (not name or not stop_city or stop_city != city
                    or (name, stop_city) in seen
                    or type(order) is not int or order <= 0
                    or type(duration) not in (int, float) or duration <= 0
                    or (type(duration) is float and not math.isfinite(duration))):
                continue
            seen.add((name, stop_city))
            result.append({"name": name, "city": stop_city, "order": order,
                           "duration_min": duration,
                           "indoor_outdoor": enum(stop.get("indoor_outdoor"),
                                                  ("indoor", "outdoor", "unknown"), "unknown")})
        # 不把缺号/重复顺序的片段伪装成有效方案。
        if sorted(s["order"] for s in result) != list(range(1, len(result) + 1)):
            return []
        return result

    city = text(state.city)
    current_stops = stops(state.stops, city)

    def alternative(value, stops_key):
        if type(value) is not dict or text(value.get("city")) != city:
            return None
        projected_stops = stops(value.get(stops_key), city)
        if not projected_stops:
            return None
        result = {"city": city, stops_key: projected_stops,
                  "reason": text(value.get("reason"))}
        if stops_key == "preview_stops":
            result["adopted"] = flag(value.get("adopted"))
        return result

    overrides = records(state.user_overrides)
    # 与状态机相同：时间优先，同时间后记录优先；只暴露当前相对语义。
    timed = [(i, item) for i, item in enumerate(overrides)
             if type(item) is dict and type(item.get("timestamp")) is str]
    latest = max(timed, key=lambda pair: (pair[1]["timestamp"], pair[0]))[1] if timed else None
    pending = alternative(state.pending_proposal, "stops")
    confirmation = ("confirmed" if latest and latest.get("kind") == "confirmation"
                    else "manual" if overrides else "none")
    return {
        "city": city, "stops": current_stops,
        "time_basis": "参考值",
        "precise_route": ({"source": text(state.precise_route.get("source")),
                           "time_basis": "精准路线"}
                          if type(state.precise_route) is dict else None),
        "state": enum(state.state, STATES, "未生成"),
        "mode": enum(state.mode, MODES, "non_task"),
        "has_user_overrides": bool(overrides),
        "model_change_requires_confirmation": bool(overrides),
        "current_confirmation": "pending" if pending else confirmation,
        "current_matches_latest_intent": (
            stops(latest.get("after"), city) == current_stops if latest else True),
        "assumptions": [{"text": text(item.get("text")),
                         "confirmed": flag(item.get("confirmed")),
                         "editable": flag(item.get("editable"))}
                        for item in records(state.assumptions) if type(item) is dict],
        "pending_proposal": pending,
        "weather_backup": alternative(state.weather_backup, "preview_stops"),
    }


def _load_itinerary_state(conv, user_id=None, current_itinerary=None, *, model_context=None):
    """恢复会话内状态；当前界面回传覆盖旧快照，不触库、不生成站点。"""
    import copy

    snapshot = copy.deepcopy(conv.profile.get("_itinerary_state") or {})
    current = copy.deepcopy(current_itinerary or {})
    # 完整的新契约快照优先；兼容旧行程缺少站点 city 的结构。
    if current.get("session_id") and "state" in current:
        snapshot = current
    if not snapshot:
        snapshot = ItineraryState(conv.session_id, user_id=user_id).to_dict()
    snapshot["session_id"] = conv.session_id
    snapshot["owner_user_id"] = user_id
    if current.get("stops"):
        city = current.get("city") or snapshot.get("city")
        snapshot["city"] = city
        snapshot["stops"] = [dict(s, city=s.get("city") or city)
                             for s in current["stops"]]
        for key in ("user_overrides", "assumptions", "weather_backup",
                    "precise_route", "time_basis"):
            if key in current:
                snapshot[key] = current[key]
        if snapshot.get("state") == "未生成":
            snapshot["state"] = "已生成"
    snapshot["time_basis"] = map_time_basis_from_storage(snapshot.get("time_basis"))
    if model_context is not None:
        from types import SimpleNamespace

        # 只读模型支路必须先于 from_dict：恢复会把 name/city 的 dict 转为 str，
        # 届时再做文本类型白名单已无法识别原始嵌套对象。默认值仅补缺失字段，
        # 原始叶子交给同一投影校验；不清洗/回写持久快照，也不改变归属检查。
        raw_context = ItineraryState(conv.session_id, user_id=user_id).to_dict()
        raw_context.update(snapshot)
        model_context.update(_project_itinerary_context(SimpleNamespace(**raw_context)))
    return ItineraryState.from_dict(snapshot)


# ──────────────────────────────────────────────────────────────
# 文旅局智能体接管
# ──────────────────────────────────────────────────────────────


def _try_delegate(conv: Conversation, user_text: str, reply: str,
                  tool_calls: list, blocked: bool,
                  region_agent) -> Optional[tuple]:
    """让地区智能体接管这轮回复

    返回 (reply, tool_calls)；不该接管返回 None（调用方保持原样）。

    接管的四个前提（全满足才接）：
      1. 有智能体 —— 调用方按地区查好传进来的
      2. 本地引擎这轮没活干 —— tool_calls 空（要排行程就别抢）
      3. 目的地没被本地数据边界拦下 —— 拦下了说明用户问的是平台管不到的城市，
         此时智能体（若有）反而更该回答，所以这条不拦，只记录
      4. 智能体自己答得出来 —— answer() 没降级

    ⚠️ 智能体答不出来（超时/报错/空回）时**不接管**，保留本地引擎的原回复。
       宁可回答得平庸，也不能给用户一句空洞的兜底 —— 那是本产品反复踩过的坑。
    """
    if region_agent is None:
        return None
    if tool_calls:
        return None                      # 本地引擎要排行程/改行程，别抢

    from app.services.conversation.routing import mentioned_region, wants_local_engine

    # 双保险：路由判定在这里再跑一次。
    # 调用方已经判过，但编排层是最后一道闸 —— 用户原话若不含城市（比如
    # 「有什么好吃的」），智能体没有立足点，不接。
    if wants_local_engine(user_text):
        return None
    region = mentioned_region(user_text)
    if not region or region != getattr(region_agent, "region", None):
        return None

    from app.services.agent_runtime import CONSENT_STORE
    if CONSENT_STORE.is_local_only(conv.session_id):
        return None
    # 仅外部机构需要外发授权；内建智能体保持本地轨道。
    if getattr(region_agent, "kind", "") == "external":
        row = getattr(region_agent, "row", None)
        if not isinstance(row, dict):
            return None                         # 身份资料缺失时禁止外发
        consent = CONSENT_STORE.get_decision(conv.session_id, row)
        if consent is None:
            disclosure = CONSENT_STORE.disclosure(conv.session_id, row)
            if disclosure.get("prompt_required"):
                conv.consent_disclosure = disclosure
            return None
        answer_kwargs = {
            "context": {"region": region}, "consent": consent,
            "personal_data": {
                "preferred_cities": [conv.profile["destination"]]
                    if conv.profile.get("destination") else [],
                "pace": conv.profile.get("pace"),
                "companion_type": conv.profile.get("companions"),
            } if consent.personal_data_opt_in else None,
        }
    else:
        answer_kwargs = {"context": {"profile": conv.profile, "turn": conv.turn}}
    try:
        res = region_agent.answer(user_text, **answer_kwargs)
    except Exception:
        return None                      # 智能体炸了，兜回本地回复

    if getattr(res, "degraded", False) or not getattr(res, "text", ""):
        return None                      # 答不出来就别硬塞

    # 接管：回复换成智能体的，工具调用清空（智能体没有行程能力）
    # 画像仍然保留 —— 用户说的话一样进了画像，下一轮本地引擎照常能用
    #
    # ⚠️ 存结构而不是光存名字：界面上要让用户看出来「现在谁在答、是哪个机构的」。
    #    只存名字的话，同名智能体（多个文旅局都叫「文旅助手」）就分不清了。
    conv.profile["_delegated_to"] = {
        "name": getattr(region_agent, "name", "") or "",
        "team": getattr(region_agent, "team_name", "") or "",
        "region": getattr(region_agent, "region", "") or "",
        "kind": getattr(region_agent, "kind", "") or "",
    }

    # ⚠️ 来源要跟着**消息**走，不能只挂在本轮结果上 ——
    #    否则载入历史会话时每条回复都退化成无身份的气泡。
    #    由调用方在 append assistant 消息时取用（见 chat() 末尾）。
    pending_source = dict(conv.profile["_delegated_to"])
    return (res.text.strip(), [], pending_source)
