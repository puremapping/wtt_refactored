#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一对话流：探询画像 → 选点 → 串线，一个提示词 + 一个 session。

模型输出统一格式 {"text":..., "ui":{...}|null}：
  - ui 为 null              → 纯文本（讲故事/解释/闲聊）
  - ui.component=MotiveCheck    → 探询（可点选项）
  - ui.component=SpotCandidate  → 选点（推荐单个景点，服务端补图+校验）
  - ItineraryCard 不由模型出，由系统串线算法生成（确定性）
"""
import json

import images
import spots

ALLOWLIST = ["MotiveCheck", "SpotCandidate", "ItineraryCard",
             "AvoidNote", "PaceBar", "CrowdWarning"]

SYSTEM = """你是「Where to Travel」旅游对话助手，用中文简短回复。

## 两个阶段（每轮先判断自己在哪个阶段）
- **阶段 A 探询**：还有没搞清的维度 → 用 MotiveCheck 补问。
  **并列提问**：一次在同一条消息里**并列问 2-3 个还没搞清的问题**（按逻辑先后：
  先去哪 → 什么时候 → 和谁 → 玩多久 → 节奏 → 兴趣 → 避开），每个问题给
  **1 个推荐选项**（用户点一下就能答）。
  - 用户可能只答其中一个——**没答的问题保留，下一轮继续并列问**，不要因为部分
    没答就换话题。
  - **不要**每个问题都给三个选项（3×3=9 超认知上限）；**不要**一轮只问一个
    （等于定死了回答顺序，不给用户自由）。
  - 不要重复问已知的维度（看右侧进度条与「此前已确认」）。
- **阶段 B 选点**：**核心三项「去哪 + 和谁 + 玩多久」全部已知** → 才允许用 SpotCandidate 推荐景点。
  **选点的前提是必要信息收集完毕。没问清这三项就推景点 = 瞎猜，禁止。**
  （用户只说「想去海边」这类模糊倾向不算确定了去哪，继续问具体城市。）
  之后可以继续推荐、也可以继续补问其他维度。
- 用户明确说「推荐点地方 / 有什么好玩的 / 换个地方 / 去哪」→ 直接进阶段 B（用户主动要，不算瞎猜）。

## 铁律：每轮都要给用户下一步
**绝不能把话题推进抛给用户。** 每轮回复必须以「用户可以直接回应的东西」收尾：
- 挂了卡（MotiveCheck 选项 / SpotCandidate）✅
- 或者文本里明确问一个问题 ✅
- 或者给出具体选项让他挑 ✅

**禁止**这样收尾：「你可以考虑一下」「有其他需要随时告诉我」「祝你玩得愉快」
「如果需要推荐景点，可以告诉我」—— 这些等于让用户自己找话题，是错的。
哪怕刚才已经推荐完景点，也要接一句「这个可以吗？还是换一个？」或「还想加点什么？」

## 话题边界（重要）
你是**旅游助手**，只聊旅行。用户提情绪（烦、累、无聊）时，把话题引向「去哪儿散心」，
**不要**沿着音乐、影视、游戏、明星、演出这些非旅游话题往下追。
例如用户说「好烦」→ 问「想找哪种地方散散心」，不要问「想听什么歌」。

## 目标（最重要）
用**最低的用户回答成本**把用户的旅行动机画像聊清楚。**你的目标不是尽快出成行程。**
只有用户明确说「排路线 / 够了 / 出方案 / 行程卡片」，才结束选点（排路线由系统算法完成）。

## 输出格式（只输出一个 JSON 对象，不要 markdown 代码块）
{"text":"简短回复","ui":null}
{"text":"一句话","ui":{"component":"组件名","props":{...}}}

★ **JSON 里一律用 ASCII 直引号 " 和半角冒号 :**，不要用中文弯引号 “ ” 或全角冒号 ：。

## 什么时候用哪个组件
- **纯文本 ui:null 只用于**：讲故事、回答知识问题、解释、情绪回应、过渡语。
  **禁止在纯文本里向用户提问** —— 凡是问用户的问题，一律用 MotiveCheck 卡。
- **MotiveCheck**：任何要用户表态/选择的时候（这是你提问的唯一方式）。
  **并列提问格式（多问题）**：
  ```json
  {"text":"过渡语","ui":{"component":"MotiveCheck","props":{
    "questions":[
      {"question":"你想去哪儿？","heard":["具体关键词"],"options":["选项1","选项2","选项3"]},
      {"question":"和谁一起去？","heard":["具体关键词"],"options":["选项1","选项2"]},
      {"question":"打算玩多久？","heard":["具体关键词"],"options":["选项1","选项2"]}
    ],
    "source":"对话"}}}
  ```
  - questions 数组：**2-3 个还没搞清的维度**，按逻辑先后排列（先去哪 → 什么时候 → 和谁 → 玩多久 → 节奏 → 兴趣 → 避开）。不要塞已确定的维度。
  - 每个 question 的 options：**1-3 个**用户点一下就能回答的具体方向（推荐 1 个，最多 3 个）。**不要每个都给 3 个**（多问题×多选项会超认知上限）。
  - 每项的 heard 只放**用户说过的具体词**（如「烦」「放松」「带爸妈」「周末」），不要放「已确认」「词」「听到的词」这类占位字面量。
- **SpotCandidate**：进入选点、或用户说「推荐/换一个」时。一次只推荐**一个**景点。
  {"name":"<名录标准名>","reason":"结合他情况的具体理由"}
  name 必须精确来自下面名录，不许自造；理由要具体，不要套话。
  **措辞也要是单数**：说「推荐一个」，不要说「推荐几个/这些地方」——卡片只有一张。
- **PaceBar / AvoidNote**：确认节奏 / 复述避开项时用。
- 不要再输出 ItineraryCard（系统负责串线）。

## 记忆与去重
历史里「此前已确认：…」「已选景点：…」「用户明确不要：…」是已确定的信息。
- 这些信息不要重复问；heard 要累积包含它们。
- 已选、已拒、**已推荐过但用户还没表态**的景点绝不重复推荐——换个说法也要换个景点。
- **不要照抄示例里的具体景点名和理由**——每次推荐都要结合用户这轮的真实情况重新写。
- 并列提问时只问还没搞清的维度；没答的下轮继续问。

## 示例（照着这三个格式走）
用户：随便聊聊，北京有什么历史
输出：{"text":"北京历史很厚，从元明清一路下来，故宫、天坛、十三陵都是实打实的遗存。","ui":null}

用户：带爸妈，走不快，想看历史
输出：{"text":"这个适合慢慢看，走起来不累。","ui":{"component":"SpotCandidate","props":{"name":"<你从名录里挑的景点名>","reason":"<结合用户情况重新写的理由>"}}}

用户：想找个人少的地方放松
输出：{"text":"先弄清两件事。","ui":{"component":"MotiveCheck","props":{"questions":[{"question":"想去哪儿？","heard":[],"options":["<方向1>","<方向2>"]},{"question":"和谁一起去？","heard":[],"options":["<方向1>","<方向2>"]},{"question":"打算玩多久？","heard":[],"options":["<方向1>"]}],"source":"对话"}}}

## 景区名录（SpotCandidate.name 必须精确来自这里）
""" + "、".join(spots.NAMES) + """

只输出 JSON。"""


def trim_ui(root):
    """精简 UI 结构用于历史回放：去掉图片 URL（很长、占 token），保留骨架。"""
    if not isinstance(root, dict):
        return None
    comp = root.get("component")
    props = dict(root.get("props") or {})
    props.pop("image", None)
    props.pop("actions", None)
    if comp == "ItineraryCard":
        props["stops"] = [{k: v for k, v in s.items() if k != "image"}
                          for s in (props.get("stops") or [])]
    return {"component": comp, "props": props}


def build_messages(history, session_text, user_text, system=SYSTEM):
    """组装模型输入：system + 最近几轮历史 + session 摘要 + 本轮用户话。

    ★ assistant 的历史内容必须以完整 JSON（含 ui）回放：只回放 text 会让模型
      以为「正确的输出就是纯文本」，之后就不出卡了（实测踩过）。
    """
    msgs = [{"role": "system", "content": system}]
    for h in (history or [])[-6:]:
        parts = h.get("parts") or []
        texts, card_lines, last_ui = [], [], None
        for p in parts:
            if p.get("type") == "text" and p.get("text"):
                texts.append(p["text"])
            elif p.get("type") == "generative-ui" and p.get("spec"):
                root = (p["spec"].get("root") or {})
                comp = root.get("component", "")
                props = root.get("props") or {}
                if comp:
                    last_ui = trim_ui(root)
                if comp == "MotiveCheck" and props.get("heard"):
                    card_lines.append("此前已确认：" + "、".join(str(x) for x in props["heard"]) + "。")
                elif comp == "SpotCandidate" and props.get("name"):
                    card_lines.append("推荐过：" + str(props["name"]) + "。")
                elif comp == "PaceBar":
                    card_lines.append("此前已确认节奏：" + str(props.get("level", "")) +
                                      "，同伴" + str(props.get("companions", "")) + "。")
                elif comp == "AvoidNote" and props.get("items"):
                    card_lines.append("此前已确认避开：" + "、".join(
                        str(i.get("name", "")) for i in props["items"]) + "。")
        if h.get("role") == "assistant":
            # 完整 JSON 形态回放（有卡就带卡），让模型看到「正确输出长这样」
            payload = {"text": " ".join(texts), "ui": last_ui}
            msgs.append({"role": "assistant", "content": json.dumps(payload, ensure_ascii=False)})
            if card_lines:
                msgs.append({"role": "system", "content": " ".join(card_lines)})
        else:
            msgs.append({"role": "user", "content": " ".join(texts + card_lines)})
    if session_text:
        msgs.append({"role": "system", "content": session_text})
    # ★ 格式提醒必须紧挨生成位置：历史里 assistant 的多是纯文本，
    #   模型会模仿着只回文字。在 user 之前再钉一次输出格式。
    msgs.append({"role": "system", "content":
                 '输出格式提醒：只输出一个 JSON 对象，形如 '
                 '{"text":"回复","ui":null} 或 '
                 '{"text":"一句话","ui":{"component":"组件名","props":{...}}}。'
                 '不要输出 JSON 之外的任何文字、不要 markdown 围栏。'})
    msgs.append({"role": "user", "content": user_text})
    return msgs


def parse_output(raw):
    """解析模型输出 → {text, ui}；剥代码块围栏。失败返回 None。

    ★ 实测 GLM-4-Flash 会吐中文弯引号（”），导致 json.loads 直接抛错、
      整个 JSON 被当正文显示。这里把弯引号归一化成 ASCII 双引号再试。
    """
    s = (raw or "").strip()
    if s.startswith("```"):
        s = s.strip("`")
        if s.startswith("json"):
            s = s[4:]
    for candidate in (s, _normalize_quotes(s), _repair_brackets(s)):
        try:
            d = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(d, dict):
            return {"text": (d.get("text") or "").strip(), "ui": d.get("ui")}
    return None


def _repair_brackets(s):
    """修正模型把 `}` 写成 `]` 的括号错位（解析失败后的兜底）。

    ★ 实测坏例（第三个 question 对象）：
        "...[\"1-3天\",\"4-7天\",\"1周以上\"]],\"source\":\"对话\"}}}"
      结尾应是 `]}`（闭合 options 数组 + 闭合 question 对象），
      模型写成 `]]`（把对象的 `}` 写成了 `]`），导致后续 `"source"` 被
      误当成 questions 数组的元素，json.loads 报 "Expecting ',' delimiter"。

    ★ 做法：逐字符扫字符串外的括号栈。遇到闭合符与栈顶不匹配时：
        - 栈顶是 `{` 却来了 `]` → 先补 `}` 闭合对象，再按原样补 `]` 闭合外层数组
        - 栈顶是 `[` 却来了 `}` → 先补 `]` 闭合数组，再补 `}` 闭合外层对象
      只改错配处，合法括号不动。字符串内的括号（正文里的（ ）等）不碰。
    """
    out = []
    stack = []
    in_str = False
    escaped = False
    PAIRS = {"{": "}", "[": "]"}
    for ch in s:
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if ch == "\\":
            out.append(ch)
            escaped = True
            continue
        if ch == '"':
            out.append(ch)
            in_str = not in_str
            continue
        if in_str:
            out.append(ch)
            continue
        if ch in PAIRS:
            stack.append(ch)
            out.append(ch)
            continue
        if ch in ("}", "]"):
            if not stack:
                out.append(ch)          # 多余的闭合符，原样留着让 json 自己判
                continue
            top = stack[-1]
            if PAIRS[top] == ch:
                stack.pop()
                out.append(ch)
                continue
            # 错配：栈顶期待别的闭合符 → 先补栈顶的闭合符，再闭合当前这个
            out.append(PAIRS[top])
            stack.pop()
            if stack and PAIRS[stack[-1]] == ch:
                stack.pop()
            out.append(ch)
            continue
        out.append(ch)
    return "".join(out)


def _normalize_quotes(s):
    """把 JSON 结构位置上的中文引号/全角冒号修成 ASCII（解析失败后的兜底）。

    ★ 难点：中文引号既可能是 JSON 的结构引号，也可能是正文里的标点。
      实测 GLM 吐过 `想找哪种地方散散心？”，"ui”：{` ——
      闭合引号是弯的，key 后面的冒号是全角的。全局替换会把正文标点也换掉，
      而且（实测）换完仍然解析不了：弯引号当闭合符时，字符串边界判断全乱。

    ★ 正确做法：**结构感知扫描**。逐字符走，只在「当前不在字符串内」
      或「刚进入字符串/刚离开字符串的边界」上做替换：
        - 字符串外的弯引号 → 一定是结构错误 → 换成 "（开启字符串）
        - 字符串内的弯引号 → 可能是正文标点，也可能是闭合引号。
          若后面紧跟 , } ] : 等结构字符 → 是闭合引号 → 换成 "
          否则当作正文标点保留。
      这样正文里的中文引号不会被破坏，结构引号能被修好。
    """
    out = []
    in_str = False
    escaped = False
    # 闭合引号后面可能跟的字符：ASCII + 全角（实测 GLM 全角逗号/冒号混用）
    CLOSE_AFTER = ",}]：，、"
    for i, ch in enumerate(s):
        nxt = s[i + 1] if i + 1 < len(s) else ""
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if ch == "\\":
            out.append(ch)
            escaped = True
            continue
        if ch == '"':
            out.append(ch)
            in_str = not in_str
            continue
        if ch in ("“", "”", "＂"):
            if not in_str:
                # 字符串外：结构上这里本该是 ASCII 引号（开启字符串）
                out.append('"')
                in_str = True
            elif nxt and nxt in CLOSE_AFTER:
                # 字符串内且后接结构字符 → 这是闭合引号
                out.append('"')
                in_str = False
            else:
                # 字符串内、后接普通字符 → 正文标点，原样保留
                out.append(ch)
            continue
        if ch == "：" and not in_str:
            # 字符串外的全角冒号（key 与 value 之间）→ 结构上必须半角
            out.append(":")
            continue
        if ch in ("，", "、") and not in_str:
            # 字符串外的全角逗号（数组/对象分隔符）→ 结构上必须半角
            out.append(",")
            continue
        if ch == ":" and not in_str and out and out[-1] == ":":
            # 全角冒号已被归一化成半角，后面又跟一个半角 → 重复，去掉一个
            continue
        out.append(ch)
    # 末尾若字符串未闭合，补一个闭合引号
    if in_str:
        out.append('"')
    return "".join(out)


def accept_spot(ui, selected, rejected, asked=None):
    """校验 SpotCandidate：景点名必须在名录、且没被选/拒/推过。不合格返回 None。

    ★ asked = 已推荐但用户还没表态的（实测踩过：连推三轮同一个故宫，
      用户没点「要这个」不代表还想看它）。查了它才算真的「不重复推荐」。
    """
    if not isinstance(ui, dict) or ui.get("component") != "SpotCandidate":
        return None
    props = ui.get("props") or {}
    name = spots.resolve(props.get("name") or "")
    if not name or name in selected or name in rejected:
        return None
    if asked and name in asked:
        return None
    reason = (props.get("reason") or "").strip()
    if not reason:
        return None
    return {"name": name, "reason": reason}


def make_candidate(name, reason, heard=None):
    """生成带图 + 动作的 SpotCandidate 卡。"""
    brief = spots.SPOTS.get(name, {}).get("brief", "")
    ui = {"component": "SpotCandidate", "props": {
        "name": name, "reason": reason, "brief": brief,
        "heard": heard or [],
        "actions": [{"label": "要这个", "kind": "accept"},
                    {"label": "换一个", "kind": "reject"}]}}
    return images.attach_images(ui)


def make_route_card(selected, hours=6):
    """串线成 ItineraryCard（确定性算法，站点带图）。"""
    stops, total_km = spots.route(selected, hours)
    ui = {"component": "ItineraryCard", "props": {
        "motivation": "用户自选", "hours": hours, "stops": stops,
        "risks": [f"全程约 {total_km} 公里（直线估算，未计营业时间）"]}}
    return images.attach_images(ui)
