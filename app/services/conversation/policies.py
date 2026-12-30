#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对话策略：意图白名单 / 工具过滤 / 数据边界 / 兜底回复

这一层是服务端对模型行为的「二次把关」—— 每个policy背后都是一次
真实踩坑（v0.3-v0.5），切勿因模型升级而随意删除。
"""
from typing import TYPE_CHECKING, Optional

import re

from app.services import cities
from app.services.conversation.itinerary_state import (
    ACTION_EXECUTED,
    ACTION_NOT_EXECUTED,
    ACTION_PENDING_CONFIRMATION,
    EXPLICIT_TASK_CONFIDENCE_THRESHOLD,
    MODE_NON_TASK,
    MODE_TASK,
    _EXPLICIT_NON_TASK_MARKERS,
    _EXPLICIT_TASK_PATTERNS,
    assert_no_bare_text_promise,
    has_promise,
)
from app.services.conversation.profile import _clean_field_value

if TYPE_CHECKING:
    from app.services.conversation.models import Conversation


def _is_current_profile_request(field: str, value, user_text: str) -> bool:
    """本轮明确肯定要求；不因抽取模型返回某值就把它升级为用户指令。"""
    from app.services.conversation.correction_guard import (
        _affirmative_remention, _clauses, _is_past_or_revoked,
        _is_negated_mention,
    )

    if _affirmative_remention(value, user_text, field):
        return True
    if not isinstance(value, (str, int, float)) or not str(value):
        return False
    # 「这次松散一点 / 我喜欢松散」等不含改回/确认词的自然明确表达。
    # 保守排除否定、历史复述；复杂纠正继续交既有守卫处理。
    clauses = _clauses(user_text)
    for index, clause in enumerate(clauses):
        # fallback 也必须使用整轮撤回作用域，不能把守卫拒绝的第一句补回来。
        if _is_past_or_revoked(clause, clauses, index, str(value), field):
            continue
        if (str(value) in clause
                and re.search(r"这次|本次|今天|现在|我要|我想要|我喜欢|希望|偏好", clause)
                and not _is_negated_mention(clause, str(value))
                and not re.search(r"不|别|没|之前|以前|原来|过去|上次|曾经", clause)):
            return True
        if field == "companions":
            # 家人词仅补强简单肯定句；复杂历史/转折的理解仍交抽取模型，
            # 不把首匹配当成强意图。无法确认的值留在最低级候选层。
            from app.services.conversation.profile import _extract_companion_from_text
            if (re.fullmatch(r"(?:这次|本次)?我[和跟].{1,6}一起(?:出游|旅行|去玩)", clause)
                    and not re.search(r"不|别|没|以前|过去|上次|曾经|但是|不过", clause)
                    and sum(bool(_extract_companion_from_text(c)) for c in clauses) == 1
                    and _extract_companion_from_text(clause) == value):
                return True
    return False


def _clean_reply(reply: str) -> str:
    """清理回复里的杂质

    实测：模型调工具时，有时会把流式响应碎片（JSON 片段）当正文吐出来，
    形如 `我查一下{"index":0,"finish_reason":"tool_calls","delta":...`
    """
    if not reply:
        return ""
    t = reply.strip()

    # 砍掉从 `{"index"` 开始的流式碎片
    for marker in ('{"index"', '{"id"', '"finish_reason"'):
        i = t.find(marker)
        if i > 0:
            t = t[:i].rstrip()
            break

    # 若是纯 JSON 对象，丢弃（不该当正文）
    if t.startswith("{") and t.endswith("}"):
        return ""

    return t.strip()


def _is_generate_intent(user_text: str) -> bool:
    """判断用户是否真的要生成行程

    实测教训：glm-4-flash 会在用户只是提问时也调 generate_itinerary。
    光靠工具描述里写「不要调用」不够，服务端要二次把关。

    这是**白名单式**判断：只有用户明确表达生成意愿才放行。
    """
    t = (user_text or "").strip()
    if not t:
        return False
    triggers = [
        "生成", "排个", "排一下", "安排", "规划", "出个", "做个",
        "看看行程", "看行程", "出方案", "怎么玩", "怎么安排",
        "换一批", "重新来", "再来一版",
    ]
    if any(k in t for k in triggers):
        return True
    # ⚠️ 「排一天的行程」「排 6 小时」这种最自然的说法不含上面任何整词 ——
    #    实测「北京帮我排一天的行程」被判成没意图，行程永远生成不出来。
    #    用正则补：排 + 可选量词 + 数字/中文数 + 天/小时/日。
    #    不能简单加「排」，否则「排队」「安排」都会误触发。
    if re.search(r"排\s*[个一]?\s*[0-9一二三四五六七八九十两]+\s*(天|日|小时|钟头)", t):
        return True
    if re.search(r"(一天|两天|半天|一日|两日).{0,4}(行程|路线|路线图)", t):
        return True
    # 「排行程 / 排下行程 / 排行程单」类口语指令（R2 真实 GLM：
    # 「别问了，直接给我排行程吧」未命中上面白名单）。
    # 仍不放宽成裸「排」（防「排队/排练」误触），且只认明确指令语境，
    # 排除一般疑问句（「你在排行程吗」「你想让我排行程吗」）。
    if re.search(r"排\s*[个下]?\s*行程单?", t) and not re.search(
        r"(吗|嘛|呢)\s*[。.!！~～\s]*$|[？?]\s*$"
        r"|(你在|想让我|要不要|是不是|能不能|可不可以|会不会|用不用|需不需要|是否)",
        t,
    ):
        return True
    return False


def _should_allow_propose(user_text: str) -> bool:
    """判断是否该允许 propose_modify

    实测教训：服务端过滤太严会让该调的也不调。
    场景「最后那个太远了，换一个」应触发 propose —— 不能因为
    它不含「生成」类词就被砍掉。
    """
    t = (user_text or "").strip()
    if not t:
        return False
    # 排除「换一批」这类整条重来的（那该走 generate）
    if any(k in t for k in ("换一批", "重新生成", "重新来", "再来一版",
                            "其他的", "别的")):
        return False
    triggers = [
        "换", "太远", "太赶", "不想去", "去掉", "删", "加一个", "加点",
        "顺序", "倒过来", "调整", "改一下", "改成", "不好", "不合适",
        "有没有别的", "还有其他",
    ]
    return any(k in t for k in triggers)


_TIME_SENSITIVE_KEYWORDS = (
    "现在", "目前", "最新", "近期", "最近", "预约", "门票", "票价",
    "多少钱", "开放时间", "营业时间", "开门", "关门", "暂停", "关闭",
    "公告", "评价", "口碑",
)

_WEB_SEARCH_QUERY_MAX_LEN = 200


def _is_time_sensitive_intent(user_text: str) -> bool:
    """判断用户是否在问时效性/事实性外部信息（G2 意图白名单）

    任一关键词子串命中即放行；非 str / 空 → False。
    """
    if not isinstance(user_text, str):
        return False
    t = user_text.strip()
    if not t:
        return False
    return any(k in t for k in _TIME_SENSITIVE_KEYWORDS)


def _sanitize_tool_calls(tool_calls: list, user_text: str,
                         has_itinerary: bool,
                         allow_web_search: bool = False,
                         non_task: bool = False) -> list:
    """服务端校验 + 过滤工具调用

    过滤规则：
      0. 非任务式硬约束（013 FR-005）：本轮全部工具调用一律丢弃（双保险，
         编排层已不给 tools）
      1. 没有行程时，不允许 propose_modify（工具层面已不给，这里是双保险）
      2. propose 需要「调整意图」，否则丢弃
      3. generate 需要「生成意图」，否则丢弃
      4. 参数非法时丢弃
      5. web_search：须 allow_web_search + 时效意图 + 合法 query（G2–G4），
         同轮最多保留 1 个
    """
    if non_task:
        return []
    out = []
    web_search_kept = False
    for tc in tool_calls or []:
        name = tc.get("name")
        # 类型防护（R3 / FR-015）：模型 arguments 可能解析出 list/str/int 等
        # 非 dict 非空值；不防护会在 args.get 处抛 AttributeError 导致 500。
        # 非 dict 一律丢弃该项（校验失败只丢弃不报错），dict 入参行为不变。
        raw_args = tc.get("args")
        if not isinstance(raw_args, dict):
            continue
        args = raw_args

        if name == "propose_modify_itinerary":
            if not has_itinerary:
                continue
            if args.get("action") not in ("replace", "remove", "add", "reorder"):
                continue
            if not _should_allow_propose(user_text):
                continue
            out.append(tc)

        elif name == "generate_itinerary":
            if not _is_generate_intent(user_text):
                continue
            out.append(tc)

        elif name == "web_search":
            if not allow_web_search:
                continue
            if web_search_kept:
                continue
            if not _is_time_sensitive_intent(user_text):
                continue
            query = args.get("query")
            if not isinstance(query, str):
                continue
            query = query.strip()
            if not query:
                continue
            query = query[:_WEB_SEARCH_QUERY_MAX_LEN]
            new_tc = dict(tc)
            new_args = dict(args)
            new_args["query"] = query
            new_tc["args"] = new_args
            out.append(new_tc)
            web_search_kept = True

    return out


def _is_supported_destination(dest: str) -> bool:
    """判断目的地是否在数据覆盖范围内

    ⚠️ 不再硬编码「北京」—— 从数据库的城市注册表判断（app/services/cities.py）。
       加第二座城市只需导入数据，不用改这里。

    ⚠️ 「未知」「不确定」这类占位词 = 用户没说过目的地 → 视为空（True）。
       不能当成「一个叫未知的城市」。
    """
    d = _clean_field_value(dest)
    if not d:
        return True
    return cities.is_supported(d)


def _substantive_fallback(conv: "Conversation",
                          non_task: bool = False) -> str:
    """正文为空且无工具调用时的兜底 —— 给实质内容，不敷衍

    优先级：有动机 → 顺着动机问最关键的一个缺口；
            没动机 → 问动机（这是产品的核心入口）。
    非任务式硬约束轮（013 FR-005）：不给追问，只自然接话。
    """
    if non_task:
        return _NON_TASK_CHAT_FALLBACK
    p = conv.profile or {}
    mot = p.get("primary")
    dest = _clean_field_value(p.get("destination"))
    hours = p.get("hours")

    if not mot:
        return ("我先问最关键的一件事：**你这次出去是为了什么？**\n\n"
                "比如想歇一歇、想陪家人、想找点新鲜感——说法随意，"
                "我按这个来挑地方。")

    if not hours:
        return f"明白，这次是「{mot}」。\n\n那你大概能空出多久？半天还是一整天？"

    if not dest:
        return (f"好，这次是「{mot}」，大概 {hours} 小时。\n\n"
                f"想去哪个城市？我目前有**{cities.supported_description()}**的完整数据。")

    return "我先把条件理一理，你要补充什么随时说。"


def _fallback_reply(tool_calls: list, conv: "Conversation",
                    non_task: bool = False) -> str:
    """模型返回 tool_calls 但 content 为空时的兜底回复

    实测：模型决定调工具时常不写正文，直接给 tool_calls。
    非任务式硬约束轮：无工具调用时只自然接话，不追问。
    """
    if non_task and not tool_calls:
        return _NON_TASK_CHAT_FALLBACK
    if not tool_calls:
        return _substantive_fallback(conv)

    tc = tool_calls[0]
    name = tc.get("name")
    args = tc.get("args") or {}

    if name == "generate_itinerary":
        return "好，我按你现在说的给你排一条行程。"

    if name == "web_search":
        return "我帮你联网查一下最新的公开信息，来源链接见右侧「来源与交叉验证」。"

    if name == "propose_modify_itinerary":
        act = args.get("action")
        target = args.get("target") or ""
        reason = args.get("reason") or ""
        label = {
            "replace": "换掉", "remove": "去掉", "add": "加一个",
            "reorder": "调整顺序", "regenerate": "重新生成",
        }.get(act, "调整")
        s = f"我建议{label}"
        if target:
            s += f"「{target}」"
        if reason:
            s += f"——{reason}"
        s += "。要改吗？"
        return s

    return "好的，我来处理。"


# ──────────────────────────────────────────────────────────────
# 013 FR-004 / FR-005：每轮模式判断与非任务式硬约束
# ⚠️ 只读复用 itinerary_state 的显式指令标记与模式枚举，不复制逻辑；
#    全部为确定性规则，零模型调用、零外部服务。
# ──────────────────────────────────────────────────────────────

# 模式判断说明：随抽取 JSON 一起输出（复用抽取调用，不新增模型调用 —— 宪法 II）
MODE_JUDGMENT_INSTRUCTION = (
    "## 本轮模式判断（013 FR-004，每轮必填）\n"
    "除画像字段外，必须在同一个 JSON 对象中额外输出以下两个判断键"
    "（它们不是画像字段，服务端会剥离，不写入用户画像）：\n"
    '- "mode": "non_task"（用户只想闲聊、没有出行任务）或 '
    '"task"（用户要求推荐或操作行程）\n'
    '- "confidence": 0.0–1.0 的数值，表示你对本轮模式判断的把握\n'
    "用户显式指令（如「只想聊聊」「不安排」「不出门」或「帮我排行程」）"
    "优先于你的判断；拿不准时把 confidence 调低，服务端会兜底非任务式。"
)

# 抽取 JSON 中的模式判断键（合并画像前必须剥离，绝不进用户画像）
MODE_JUDGMENT_PROFILE_KEYS = ("mode", "confidence", "mode_judgment")

# 非任务式回复硬约束：追问句与行程动作/承诺句识别（确定性，不靠模型自觉）
_NON_TASK_QUESTION_MARKERS = (
    "？", "?", "要不要", "好吗", "方便告诉我", "请问", "愿不愿意",
    "能不能告诉我", "可以告诉我", "告诉我你", "说说你想", "是否可以",
    "你想不想", "你想", "想去哪", "想去哪个", "选一个", "你希望",
)
_NON_TASK_ACTION_MARKERS = (
    "生成行程", "排行程", "排个行程", "排一下行程", "排一份行程",
    "安排行程", "看看行程", "我来帮你", "我帮你", "帮你排", "帮你生成",
    "给你排", "给你生成", "我这就", "马上帮", "接下来我",
)
_NON_TASK_CHAT_FALLBACK = "好，我听着，咱们随意聊。"

# 行程动作类工具（下游管线会紧接着执行）
_ITINERARY_ACTION_TOOLS = ("generate_itinerary", "propose_modify_itinerary")


def _append_mode_judgment_instruction(messages: list) -> list:
    """把模式判断说明追加进抽取调用消息（只追加，不改 prompts.py 既有模板）。"""
    msgs = [dict(m) for m in (messages or [])]
    msgs.append({"role": "system", "content": MODE_JUDGMENT_INSTRUCTION})
    return msgs


def _parse_mode_judgment(extracted) -> tuple:
    """解析抽取 JSON 中的本轮模式判断。

    返回 (model_mode, model_confidence, judged)；judged=True 表示模型本轮
    确实给出了判断（哪怕置信不足），供「置信不足兜底非任务式」与
    「旧调用方无判断数据」区分（后者不改写既有回复语义）。
    """
    if not isinstance(extracted, dict):
        return None, None, False
    src = extracted.get("mode_judgment")
    if isinstance(src, dict):
        raw_mode, raw_conf = src.get("mode"), src.get("confidence")
    else:
        raw_mode, raw_conf = extracted.get("mode"), extracted.get("confidence")
    mode = raw_mode.strip().lower() if isinstance(raw_mode, str) else None
    if mode not in (MODE_NON_TASK, MODE_TASK):
        mode = None
    conf = None
    if isinstance(raw_conf, (int, float)) and not isinstance(raw_conf, bool):
        conf = float(raw_conf)
        if not (0.0 <= conf <= 1.0):
            conf = None
    # 有键但无效也是一次异常判断，不能伪装成旧协议缺失。
    judged = any(key in extracted for key in MODE_JUDGMENT_PROFILE_KEYS)
    return mode, conf, judged


def _explicit_mode(user_text: str) -> Optional[str]:
    """用户显式指令判定（013 FR-004）：显式非任务式标记优先，其次任务式模式。

    两者都没有命中返回 None，交给模型判断与兜底。
    """
    t = str(user_text or "")
    if any(m in t for m in (*_EXPLICIT_NON_TASK_MARKERS, "只聊聊", "就聊聊")):
        return MODE_NON_TASK
    if (any(re.search(p, t) for p in _EXPLICIT_TASK_PATTERNS)
            or _is_generate_intent(t)):
        return MODE_TASK
    return None


def _decide_mode(user_text: str, model_mode: Optional[str] = None,
                 model_confidence: Optional[float] = None, *,
                 enabled: bool = True, explicit_override: bool = True,
                 threshold: float = EXPLICIT_TASK_CONFIDENCE_THRESHOLD,
                 fallback_mode: str = MODE_NON_TASK,
                 judgment_present: Optional[bool] = None) -> tuple:
    """每轮模式决策（FR-004）：用户显式指令 > 模型判断（达置信阈值）> 兜底。

    返回 (mode, mode_source, enforce_non_task)。旧协议缺失判断保守标记
    non_task（不授权动作），但不改写既有回答；实际异常/低置信判断仍硬约束。
    """
    # 显式指令是契约硬约束，不允许配置开关降级其优先级。
    explicit = _explicit_mode(user_text)
    if explicit:
        return explicit, "explicit_user", explicit == MODE_NON_TASK
    present = (model_mode is not None or model_confidence is not None
               if judgment_present is None else judgment_present)
    if not present:
        return MODE_NON_TASK, "legacy_missing", False
    judged = bool(enabled) and model_mode in (MODE_NON_TASK, MODE_TASK)
    if (judged and isinstance(model_confidence, (int, float))
            and model_confidence >= threshold):
        return model_mode, "model", model_mode == MODE_NON_TASK
    return MODE_NON_TASK, "fallback", True


def _is_non_task_violating(sentence: str) -> bool:
    """非任务式违规句：含追问特征或行程动作/承诺特征。"""
    return (any(k in sentence for k in _NON_TASK_QUESTION_MARKERS)
            or any(k in sentence for k in _NON_TASK_ACTION_MARKERS))


def _enforce_non_task_reply(reply: str) -> str:
    """非任务式硬约束（FR-005）：剔除追问句与行程动作/承诺句。

    确定性句子级过滤，零模型调用；全部被剔除时给固定非追问闲聊话术，
    绝不返回空串。
    """
    text = (reply or "").strip()
    if not text:
        return _NON_TASK_CHAT_FALLBACK
    sentences = [s for s in re.split(r"(?<=[。！？!?；;\n])|\n", text)
                 if s and s.strip()]
    kept = [s for s in sentences if not _is_non_task_violating(s)]
    cleaned = "".join(kept).strip()
    if not cleaned or _is_non_task_violating(cleaned):
        return _NON_TASK_CHAT_FALLBACK
    return cleaned


def _turn_action_result(state, *, user_text: str, mode: str, reply: str,
                        tool_calls: list, candidate_stops=None,
                        city: str = None, assumptions=None,
                        timestamp: str = None,
                        context_reason: str = "") -> dict:
    """按 ItineraryState.handle_turn 产出契约 §1.2 的每轮 action_result。

    分级规则：
      - 行程动作已在 tool_calls 排队（下游管线紧接着执行）→ generate 记
        executed（站点与用时以管线产出为准）；propose 记 pending_confirmation
        （模型提议须请示，不得自动覆盖）—— 仅在 handle_turn 因缺站点候选
        未落地状态时按此分级，状态校验失败仍如实记 not_executed 及原因；
      - 模型只口头承诺而无动作 → handle_turn 确定性兜底或明确「未执行及原因」；
      - 非任务式 → 不执行行程动作并说明，隐式偏好已由 handle_turn 记录；
      - 结果必须通过 assert_no_bare_text_promise（承诺必带 action_result）。
    全程零模型调用、零外部服务。
    """
    actions = [tc for tc in (tool_calls or [])
               if isinstance(tc, dict) and tc.get("name") in _ITINERARY_ACTION_TOOLS]
    model_action = actions[0] if actions else None
    try:
        result = state.handle_turn(
            user_text=user_text, mode=mode, reply=reply,
            model_action=model_action, candidate_stops=candidate_stops,
            city=city, assumptions=assumptions, timestamp=timestamp)
        out = result.to_dict()
    except Exception as e:                      # 状态校验失败：如实记未执行
        out = {
            "mode": mode, "reply": reply,
            "action_result": ACTION_NOT_EXECUTED,
            "needs_confirmation": False,
            "reason": f"行程表状态校验失败，未执行行程动作：{e}",
            "confirmation_prompt": "",
            "itinerary": state.to_dict(),
        }

    if actions and out.get("action_result") == ACTION_NOT_EXECUTED:
        name = actions[0].get("name")
        reason = str(out.get("reason") or "")
        if name == "generate_itinerary" and "缺少" in reason:
            # 这里只编排，不把排队冒充执行成功；路由执行后须回填最终结果。
            out["reason"] = "生成动作已提交，但行程管线尚未执行，本轮未修改行程表"
        elif (name == "propose_modify_itinerary"
              and "缺少可执行的站点变更内容" in reason):
            out["action_result"] = ACTION_PENDING_CONFIRMATION
            out["needs_confirmation"] = True
            out["confirmation_prompt"] = "是否按模型提议修改当前行程？"
            out["reason"] = "模型提议修改行程，等待用户确认，未直接覆盖行程表"
    elif mode == MODE_NON_TASK:
        out["reason"] = (out.get("reason")
                         or "非任务式聊天模式，不执行行程动作也不追问")
    elif (tool_calls or []) and not actions and not has_promise(reply):
        out["reason"] = "本轮仅执行联网检索，未修改行程表"

    if out.get("action_result") == ACTION_NOT_EXECUTED:
        if context_reason:
            out["reason"] = context_reason
        out["reason"] = out.get("reason") or "本轮未执行行程动作"
    assert_no_bare_text_promise(reply, out.get("action_result"),
                                out.get("reason") or "")
    return out
