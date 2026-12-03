#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wtt_genui_probe 服务：一个完整对话流（探询 → 选点 → 串线）+ 静态资源。

模型走智谱 GLM-4-Flash（与主项目同款，key 从 .env 读）。
所有交互都在 /api/chat 一个端点里，靠 action 区分意图：
  text           普通发言（模型决定回文本 / MotiveCheck / SpotCandidate）
  accept/reject  对 SpotCandidate 表态（选中 / 换一个）
  route          把已选点串成路线（纯算法，不调模型）

    python server.py  →  http://127.0.0.1:8765/
"""
import json
import os
import re
import urllib.request
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
PORT = 8765


def _load_env():
    """把 .env 读进 os.environ（不覆盖已有值）。必须在读 GLM 配置前调用。"""
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())


_load_env()

import images           # Wikimedia 配图 + 署名
import select_flow as sf  # 统一提示词 / 解析 / 配图 / 串线
import session_store as store  # session 状态

GLM_API_KEY = os.environ.get("GLM_API_KEY", "")
GLM_BASE_URL = os.environ.get("GLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4/")
MODEL = os.environ.get("GLM_MODEL", "glm-4-flash")
GATEWAY = GLM_BASE_URL.rstrip("/") + "/chat/completions"
ALLOWLIST = sf.ALLOWLIST


def call_model(messages, max_tokens=2048):
    """调 GLM，返回正文；失败返回 None。

    ★ 用 response_format=json_object 强制 JSON：GLM-4-Flash 不强制时经常
      回裸纯文本或包 markdown 围栏，导致卡片丢失（实测）。
    """
    payload = json.dumps({
        "model": MODEL, "messages": messages, "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }).encode("utf-8")
    req = urllib.request.Request(
        GATEWAY, data=payload,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {GLM_API_KEY}"})
    try:
        r = urllib.request.urlopen(req, timeout=60)
        d = json.loads(r.read())
        return d["choices"][0]["message"].get("content") or ""
    except Exception as e:
        print(f"[probe] model call failed: {type(e).__name__}: {str(e)[:120]}")
        return None


def build_reply(text, ui):
    """把 text + ui 组装成一条 assistant 消息。校验白名单 + 配图。"""
    text = (text or "").strip()
    parts = []
    if isinstance(ui, dict) and ui.get("component") in ALLOWLIST:
        if ui["component"] == "ItineraryCard":
            ui = None          # 行程卡只由系统串线生成，不接受模型自出
        else:
            ui = images.attach_images(ui)
    else:
        ui = None
    if not text:
        text = "（这轮没有文字说明）" if not ui else "给你看这个："
    parts.append({"type": "text", "text": text})
    if ui:
        parts.append({"type": "generative-ui", "spec": {"root": ui}})
    return {"id": "m-" + uuid.uuid4().hex[:8], "role": "assistant", "parts": parts}


def reply_text_only(text):
    return {"id": "m-" + uuid.uuid4().hex[:8], "role": "assistant",
            "parts": [{"type": "text", "text": text}]}


def ensure_next_step(text, ui, st):
    """强制约束：每轮回复必须给用户下一步可做的事，不能把话题推进抛给用户。

    三层判据（任一满足即通过）：
      ① 挂了卡（MotiveCheck / SpotCandidate / ItineraryCard…）= 用户有可点/可看的东西
      ② 文本里有疑问句 = 在主动提问
      ③ 文本里给了明确选项或邀请动作

    都不满足 → 补一句下一步引导（按阶段选合适的问法）。
    实测模型常以「你可以考虑…」「祝你愉快」收尾，把推进权丢回用户。
    """
    if isinstance(ui, dict) and ui.get("component"):
        return text, ui

    blob = (text or "").strip()
    if not blob:
        return text, ui

    has_question = any(q in blob for q in ("？", "?", "呢", "吗"))
    has_invite = any(k in blob for k in (
        "要不要", "想不想", "可以告诉我", "跟我说说", "你想", "你更", "还是",
        "选一个", "挑一个", "试试"))

    if has_question or has_invite:
        return text, ui

    # 没给下一步 → 按阶段补
    ready, _, missing = store.profile_readiness(st)
    if st.get("selected"):
        tail = "还想再加一个点，还是现在就给你排路线？"
    elif ready:
        tail = "要我推几个具体的地方看看吗？"
    elif missing:
        tail = f"先说说你的{'、'.join(missing[:1])}吧——这样推荐才准。"
    else:
        tail = "你想从哪儿说起？"
    return (blob + " " + tail).strip(), ui


def force_motive(st, user_text, last_text):
    """兜底：模型用纯文本提问（没出卡）时，强制把它变成 MotiveCheck 卡。

    返回 (text, ui)；text 与卡片配套，避免「文字说A、卡片是B」。
    """
    prompt = (
        "用户在和你聊旅行需求。把你想问的问题做成可点选的卡片。\n"
        "**并列提问**：一次问 2-3 个还没搞清的问题，按逻辑先后排"
        "（先去哪 → 什么时候 → 和谁 → 玩多久 → 节奏 → 兴趣）。\n"
        "每个问题给 1-3 个点一下就能答的具体选项，不要每个都给 3 个。\n"
        "只输出一个 JSON：\n"
        '{"text":"一句话","ui":{"component":"MotiveCheck","props":'
        '{"questions":[{"question":"问句","heard":["用户说过的词"],"options":["选项1","选项2"]},'
        '{"question":"问句2","heard":[],"options":["选项1"]}],"source":"对话"}}}\n'
        "规则：options 必须是用户点一下就能回答的**具体方向**，不要抽象词。\n"
        "heard 只放用户真实说过的词，不要写「已确认」之类占位。\n"
        "你刚才想问：" + (last_text or "") + "\n"
        "用户这轮说：" + (user_text or "") + "\n"
        + (("此前已确认：" + "、".join(st["heard"])) if st["heard"] else "")
    )
    raw = call_model([{"role": "user", "content": prompt}])
    parsed = sf.parse_output(raw)
    if not parsed:
        return None
    ui = parsed.get("ui")
    if isinstance(ui, dict) and ui.get("component") == "MotiveCheck":
        props = ui.get("props") or {}
        questions, merged = normalize_motive(props, st)
        if questions:
            props["questions"] = questions
            props["heard"] = clean_heard(st, merged)
            ui["props"] = props
            return (parsed.get("text") or last_text or "", ui)
    return None


def force_candidate(st, user_text):
    """兜底：强制模型输出一个 SpotCandidate（紧凑提示词，比大 SYSTEM 可靠）。

    ★ 模型可能无视「已推荐过不要推」的约束、又挑同一个 → 最多重试 3 次。
      每次失败就把「它这次挑的那个名字」加进禁推名单，逼它换。
    """
    asked = list(st.get("asked") or [])
    for _ in range(3):
        cand, tried = _one_candidate(st, user_text, asked)
        if cand:
            return cand
        if tried and tried not in asked:
            asked.append(tried)      # 它又挑了同一个 → 加进禁推，逼它换
    return None


def _one_candidate(st, user_text, asked):
    """跑一次选点。asked 是禁推名单（已选+已拒+已推过）。

    返回 (卡片, None) 或 (None, 它挑的名字)。
    """
    ban = "、".join(st["selected"] + st["rejected"]) or "（无）"
    asked_txt = "、".join(asked) or "（无）"
    prompt = (
        "你是选点助手。从下面名录里挑【一个】最合适的景点推荐给用户，"
        "不要重复已选、用户已拒绝、或已经推荐过但用户还没表态的。\n"
        "只输出一个 JSON，不要任何其他文字：\n"
        '{"text":"一句话理由","ui":{"component":"SpotCandidate","props":'
        '{"name":"标准名","reason":"结合用户情况的具体理由"}}}\n'
        "名录：" + "、".join(sf.spots.NAMES) + "\n"
        "已选/已拒（绝对不要推）：" + ban + "\n"
        "已推荐过但用户没表态（也不要再推）：" + asked_txt + "\n"
        "用户情况：" + (user_text or "") + "\n"
        + (("此前已确认：" + "、".join(st["heard"])) if st["heard"] else "")
    )
    raw = call_model([{"role": "user", "content": prompt}])
    parsed = sf.parse_output(raw)
    if not parsed:
        return None, None
    ui = parsed.get("ui")
    ok = sf.accept_spot(ui, st["selected"], st["rejected"], asked)
    if not ok:
        # 取出它挑的名字（即使被禁推，也能记下来当禁推项）
        tried = None
        if isinstance(ui, dict):
            tried = sf.spots.resolve((ui.get("props") or {}).get("name") or "") or None
        return None, tried
    return sf.make_candidate(ok["name"], ok["reason"], st["heard"]), None


HEARD_PLACEHOLDERS = {
    "已确认的词", "已确认", "词", "听到的词", "具体关键词", "关键词",
    "确认的信息", "已确认信息",
}

ROUTE_KEYWORDS = ("排路线", "够了", "出方案", "直接安排", "就这样",
                  "行程卡片", "行程卡", "给我行程", "生成行程", "路线")


def _is_clean_heard(s):
    """是不是一个干净的关键词（不是占位/问句/选项串/过长串）。"""
    if not s or s in HEARD_PLACEHOLDERS:
        return False
    if "?" in s or "？" in s or "/" in s or "／" in s:
        return False
    if len(s) > 12:
        return False
    return True


def clean_heard(st, raw_heard):
    """合并 heard：保留用户说过的具体词，剔除占位字面量与误塞的选项串。

    ★ 模型会把两类垃圾塞进 heard，实测见过，必须过滤：
      ① 提示词示例值（「已确认的词」）
      ② 整条问句+选项（「您打算先去哪里旅行？上海 / 北京 / 杭州」）——
         这不是关键词，前端 chip 会撑成多行。
    """
    merged = list(st["heard"])
    for x in raw_heard or []:
        s = str(x).strip()
        if _is_clean_heard(s) and s not in merged:
            merged.append(s)
    st["heard"] = merged
    return merged


def strip_count_claim(text_out, questions):
    """模型文案里写「先弄清两件事」却列了 N 个问题 → 抹掉数字措辞。

    前端卡片标题按实际题数显示，这个数字是重复且常错的。
    """
    if re.search(r"[两三四五六七八九\d]+\s*件[事]?", text_out or ""):
        return ""
    return text_out


# 问题文本 → 维度 的识别词（用于过滤掉已收集维度的问题）
QUESTION_DIM_HINTS = {
    "目的地": ("去哪", "哪里", "哪个城市", "目的地", "想去"),
    "同伴": ("和谁", "和家里", "几个人", "同伴", "一起"),
    "时长": ("多久", "多长时间", "玩几天", "几天", "时间", "天"),
    "节奏": ("节奏", "快", "慢", "悠闲", "紧凑", "赶"),
    "兴趣": ("兴趣", "喜欢", "想看", "想玩", "景点", "活动"),
    "避开": ("避开", "不想", "不喜欢", "讨厌"),
}


def _question_dimension(qtext):
    """一个问句问的是哪个维度（匹配不到返回 None）。"""
    for dim, hints in QUESTION_DIM_HINTS.items():
        if any(h in qtext for h in hints):
            return dim
    return None


def normalize_motive(props, st=None):
    """把 MotiveCheck 的 props 规范化成统一的 questions 数组。

    兼容两种模型输出：
      ① 新格式 props.questions = [{question, heard, options}, ...]  （并列提问）
      ② 旧格式 props.heard + props.options                        （单问题）
    统一后 props.questions 是唯一事实源；props.heard 保留为所有问题 heard 的并集
    （给前端「听到这些」显示用，也给老代码路径兜底）。

    ★ st 传入时，过滤掉「已收集维度」的问题——模型会重复问已经答过的
      （实测：用户答了「家人」「4-5天」，下一轮又被问和谁/玩多久）。

    返回 (questions, merged_heard)；无法解析时返回 ([], [])。
    """
    props = props if isinstance(props, dict) else {}
    raw = props.get("questions")
    questions = []
    if isinstance(raw, list):
        for q in raw:
            if not isinstance(q, dict):
                continue
            text = (q.get("question") or q.get("text") or "").strip()
            opts = [str(o).strip() for o in (q.get("options") or []) if str(o).strip()]
            heard = [str(h).strip() for h in (q.get("heard") or []) if str(h).strip()]
            if not text or not opts:
                continue          # 没问句或没选项 → 不可用，丢掉
            questions.append({"question": text, "options": opts[:3],
                              "heard": [h for h in heard if _is_clean_heard(h)]})
    if not questions:
        # 旧格式 → 单问题数组
        opts = [str(o).strip() for o in (props.get("options") or []) if str(o).strip()]
        heard = [str(h).strip() for h in (props.get("heard") or []) if str(h).strip()]
        if opts:
            questions.append({"question": "", "options": opts[:3],
                              "heard": [h for h in heard if _is_clean_heard(h)]})
    # ★ 过滤已收集维度的问题（模型会重复问已经答过的）
    if st is not None:
        status = store.profile_status(st)
        before = len(questions)
        filtered = [q for q in questions
                    if (dim := _question_dimension(q["question"])) is None
                    or status.get(dim) != "done"]
        # 保底：全被过滤掉就留第一个（宁可重复，也不能一轮什么都不问）
        questions = filtered if filtered else questions[:1]
        if len(filtered) < before:
            print(f"[probe] 过滤掉 {before - len(filtered)} 个已收集维度的问题")

    # ★ 服务端硬上限：抄 Layla 的并列提问是 2-3 个，模型会吐 6 个甚至更多。
    #   截断到 3 个，避免一轮甩用户一长串问题（实测踩过）。
    MAX_QUESTIONS = 3
    questions = questions[:MAX_QUESTIONS]

    merged = []
    for q in questions:
        for h in q["heard"]:
            if h not in merged:
                merged.append(h)
    return questions, merged


def harvest_heard(history, st):
    """从 history 里的 MotiveCheck.heard 累积画像关键词到 session。

    前端 history 只传消息，不传服务端 state；heard 必须从卡片里回收，
    否则每轮摘要都缺「此前已确认」，模型会重复问。
    """
    for h in history or []:
        for p in h.get("parts") or []:
            if p.get("type") != "generative-ui":
                continue
            root = ((p.get("spec") or {}).get("root") or {})
            if root.get("component") == "MotiveCheck":
                for x in (root.get("props") or {}).get("heard") or []:
                    store.add(st, "heard", str(x))


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(STATIC), **kw)

    def _json_response(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        # 探针项目：静态资源一律禁缓存，避免改完前端浏览器还在跑旧 JS
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

    def do_GET(self):
        if self.path.split("?")[0] == "/api/messages":
            data = json.loads((ROOT / "messages.json").read_text(encoding="utf-8"))
            return self._json_response(data)
        return super().do_GET()

    def do_POST(self):
        if self.path.split("?")[0] != "/api/chat":
            return self._json_response({"error": "not found"}, 404)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            req = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self._json_response({"error": "bad json"}, 400)

        sid, st = store.get_or_create(req.get("session_id"))
        action = req.get("action")
        text = (req.get("text") or "").strip()
        history = req.get("history") or []
        harvest_heard(history, st)   # 从卡片回收已确认信息

        # 用户真实输入（自由打字或点选选项）直接回收进 heard —— 进度栏靠它实时前进
        if text:
            store.collect_from_text(st, text)

        # 统一响应里的画像进度（右侧栏清单用）
        def profile_payload():
            status = store.profile_status(st)
            ready, _, _ = store.profile_readiness(st)
            return {"status": status,
                    "done": sum(1 for v in status.values() if v == "done"),
                    "total": len(status),
                    "ready": ready,
                    "core": list(store.CORE_DIMENSIONS)}

        # ---- 排路线：纯算法，不调模型 ----
        if action == "route":
            if not st["selected"]:
                return self._json_response({"session_id": sid, "selected": [],
                    "profile": profile_payload(),
                    "message": reply_text_only("还没选景点，先挑几个吧。")})
            card = sf.make_route_card(st["selected"])
            msg = {"id": "route-" + uuid.uuid4().hex[:6], "role": "assistant",
                   "parts": [
                       {"type": "text", "text": f"把你选的 {len(st['selected'])} 个点串成路线："},
                       {"type": "generative-ui", "spec": {"root": card}}]}
            return self._json_response({"session_id": sid, "selected": st["selected"],
                                        "profile": profile_payload(),
                                        "message": msg, "phase": "route"})

        # ---- 选点表态：更新状态后让模型继续 ----
        if action in ("accept", "reject"):
            spot = (req.get("spot") or "").strip()
            if action == "accept":
                store.add(st, "selected", spot)
                user_text = f"我要这个：{spot}。继续推荐下一个，或者问我别的。"
            else:
                store.add(st, "rejected", spot)
                user_text = f"换一个（不要{spot}）。"
        elif text:
            user_text = text
            st["turns"] += 1
            wants_route = any(k in text for k in ROUTE_KEYWORDS)
            # 用户要行程 → 纯算法出路线（有选点时）
            if wants_route and st["selected"]:
                card = sf.make_route_card(st["selected"])
                msg = {"id": "route-" + uuid.uuid4().hex[:6], "role": "assistant",
                       "parts": [
                           {"type": "text", "text": f"把你选的 {len(st['selected'])} 个点串成路线："},
                           {"type": "generative-ui", "spec": {"root": card}}]}
                return self._json_response({"session_id": sid, "selected": st["selected"],
                                            "profile": profile_payload(),
                                            "message": msg, "phase": "route"})
            # 还没选点却要行程 → 说清楚，并直接推一个候选（不空手）
            if wants_route and not st["selected"]:
                cand = force_candidate(st, text)
                parts = [{"type": "text", "text": "还没选景点，先看看这个合不合适："}]
                if cand:
                    store.add(st, "asked", cand["props"]["name"])
                    parts.append({"type": "generative-ui", "spec": {"root": cand}})
                else:
                    parts = [{"type": "text", "text": "还没选景点，先跟我说说想去哪儿？"}]
                return self._json_response({"session_id": sid, "selected": st["selected"],
                    "profile": profile_payload(),
                    "message": {"id": "m-" + uuid.uuid4().hex[:8], "role": "assistant",
                                "parts": parts}})
        else:
            return self._json_response({"error": "empty"}, 400)

        # ---- 调模型 ----
        msgs = sf.build_messages(history, store.summary(st), user_text)
        raw = call_model(msgs)
        parsed = sf.parse_output(raw) if raw else None
        if not parsed:
            # 模型没按 JSON 格式回（逗纯文本）→ 原话当纯文本，别中断对话
            fallback = (raw or "").strip()
            t, u = ensure_next_step(fallback or "（模型没回复）", None, st)
            return self._json_response({"session_id": sid, "selected": st["selected"],
                "profile": profile_payload(),
                "message": reply_text_only(t)})

        text_out, ui = parsed["text"], parsed["ui"]

        # MotiveCheck：规范化成 questions 数组 + 服务端合并 heard（累积 + 剔除占位字面量）
        if isinstance(ui, dict) and ui.get("component") == "MotiveCheck":
            props = ui.get("props") or {}
            questions, merged = normalize_motive(props, st)
            if not questions:
                ui = None          # 没法渲染 → 当没出卡，交给后续兜底
            else:
                props["questions"] = questions
                props["heard"] = clean_heard(st, merged)
                ui["props"] = props
                # ★ 文案与卡片数量一致：模型常写「先弄清两件事」却列 3 个问题。
                #   前端卡片标题已按实际题数显示，这种数字措辞是重复的、还会说错。
                text_out = strip_count_claim(text_out, questions)

        # ★ 服务端门禁（不靠模型自觉）：核心三项没齐、用户也没主动要推荐时，
        #   即使模型出了 SpotCandidate 也不许推——选点的前提是必要信息收集完毕。
        #   （实测：用户只点「想去海边」就被推了奥林匹克公园，2/7 就开推。）
        ready, _, missing = store.profile_readiness(st)
        user_asked_recommend = any(
            k in user_text for k in
            ("推荐", "好玩的", "有什么景点", "直接安排", "给我行程", "出方案"))
        gate_blocks = (not ready) and (not st["selected"]) and (not user_asked_recommend)
        gate_blocked = False   # 本次是否被门禁拦下（拦下后要补一张探询卡）
        if gate_blocks and isinstance(ui, dict) and ui.get("component") == "SpotCandidate":
            gate_blocked = True
            ui = None
            text_out = ""      # 文案一并抹掉，避免出现「推荐一个」却没卡

        # SpotCandidate：服务端校验（名录内、没选过/拒过/推过），不合法就不出卡
        if isinstance(ui, dict) and ui.get("component") == "SpotCandidate":
            ok = sf.accept_spot(ui, st["selected"], st["rejected"], st.get("asked"))
            if ok:
                store.add(st, "asked", ok["name"])
                ui = sf.make_candidate(ok["name"], ok["reason"], st["heard"])
            else:
                ui = None
                text_out = text_out or "换一个方向？我再想想别的。"

        # ★ 兜底：该选点却没出卡（模型偏爱纯文本）→ 强制重试一次
        #   判断依据是「画像是否充分」，不是轮数：画像没齐就给足探询空间
        need_candidate = (
            (not gate_blocks) and (
                action in ("accept", "reject")
                or bool(st["selected"])
                or ready
                or any(k in user_text for k in ("推荐", "好玩", "去哪", "换个", "有什么景点", "逛逛"))
            )
        )
        if need_candidate and not (isinstance(ui, dict) and ui.get("component") == "SpotCandidate"):
            cand = force_candidate(st, user_text)
            if cand:
                store.add(st, "asked", cand["props"]["name"])
                ui = cand
                # ★ 文案必须跟卡片一致：模型原来的 text 里可能列了别的（甚至是幻觉地名）
                text_out = f"推荐一个：{cand['props']['name']}。"

        # ★ 兜底：探询阶段用纯文本提问（带问号）却没出卡 → 强制变成 MotiveCheck
        elif (not ui) and (gate_blocked or "？" in text_out or "?" in text_out) and not st["selected"]:
            got = force_motive(st, user_text, text_out or "还差几项信息，先问清楚：")
            if got:
                text_out, m = got
                ui = images.attach_images(m)

        # ★ 走向判断：本轮回复必须给用户下一步（不能把推进抛回给用户）
        text_out, ui = ensure_next_step(text_out, ui, st)
        msg = build_reply(text_out, ui)
        return self._json_response({"session_id": sid, "selected": st["selected"],
                                    "profile": profile_payload(),
                                    "message": msg, "phase": st["phase"]})

    def log_message(self, fmt, *args):
        print("[probe] " + fmt % args)


if __name__ == "__main__":
    print(f"wtt_genui_probe → http://127.0.0.1:{PORT}/  (model={MODEL})")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
