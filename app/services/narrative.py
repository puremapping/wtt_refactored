#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
行程叙述 + 可解释推荐

把结构化的行程数据交给 LLM，生成：
  1. 行程叙述（人话）
  2. 每条推荐的可解释理由（自然语言）
  3. 整体评估（强度、风险、建议）

设计参考 ITINERA 的 Prompt 范式（docs/research/arxiv-findings.md）：
  - 角色设定 + 任务概述 + 输出规范
  - 强制 JSON 输出，禁止多余解释
"""
from app.services.llm import LLM

NARRATIVE_PROMPT = """你是旅行规划助手。用户告诉我这次旅行的动机和行程安排，你负责把它讲成一段自然、有画面感的叙述。

## ⚠️ 硬性约束（必须遵守）
**只能提到下面「行程安排」里列出的景点。**
- 不要添加任何未列出的景点、地标、街道、餐厅
- 不要编造营业时间、票价、具体地址等你不知道的信息
- 不确定的事就不要说，宁可少说

## 写作要求
1. 用第二人称"你"，像朋友在给建议
2. 结合动机解释"为什么这条路线适合你"
3. 提到具体的景点名和到达时间
4. 指出需要注意的地方（人流、交通）
5. 150-250 字，纯文本，不要 Markdown 标记

只返回叙述文本，不要任何前缀或解释。
"""


def _real_name_variants(stops: list) -> list:
    """真实站点的全称 + 已支持后缀去短名，按长度倒序（便于最长匹配剥离）"""
    suffixes = ("风景区", "旅游区", "景区", "博物馆", "博物院", "纪念馆", "公园")
    names = set()
    for s in stops or []:
        n = (s or {}).get("name") if isinstance(s, dict) else None
        if not n:
            continue
        names.add(n)
        for suf in suffixes:
            if n.endswith(suf) and len(n) > len(suf):
                names.add(n[:-len(suf)])
    return sorted(names, key=lambda x: (-len(x), x))


def _split_fake_mentions(word: str, real_names: list) -> list:
    """从正则候选片段里剥离所有真实站名/简称，返回残留的、仍以景点后缀结尾的虚构片段。

    例如「天坛公园和中山公园」剥离「天坛公园」后残留「和中山公园」→ 报告；
    「到达天坛公园」剥离后只剩「到达」→ 无残留，不报告。
    """
    import re
    residual = word
    for r in real_names:
        if r and r in residual:
            residual = residual.replace(r, " ")
    pattern = (r"[\u4e00-\u9fa5]{2,10}"
               r"(?:景区|风景区|公园|博物馆|纪念馆|寺|宫|园|塔|桥|长城|"
               r"胡同|大街|广场|大学|美术馆|艺术区)")
    return [m.group(0).strip() for m in re.finditer(pattern, residual) if m.group(0).strip()]


def _verify_narrative(text: str, stops: list) -> tuple:
    """校验叙述里有没有幻觉景点

    返回 (是否通过, 可疑提及列表)

    做法：从叙述里找出「看起来像景点名」的词（含「景区/公园/博物馆/寺/宫/园」
    等后缀），检查是否都在实际站点里。不在的就是疑似幻觉。

    边界拆分（002 US1 / R1）：正则 {2,10} 前缀会把上下文一起抓进来，候选片段里
    可能同时含真实站名和虚构地点（「天坛公园和中山公园」）。旧实现「片段任意位置
    含真实站名就整体放行」会漏报。现在对每个候选片段先剥离全部真实站点全称/简称，
    若残留部分仍以景点后缀结尾则报告为可疑（见 _split_fake_mentions）。

    已知局限：无景点后缀的幻觉（「杭州西湖」）抓不到 —— 不引 NER 的
    前提下接受此取舍，第一道防线是 prompt 的硬性约束。
    """
    import re
    if not text:
        return True, []

    real_names = _real_name_variants(stops)

    # 找出叙述里带景点特征后缀的词
    pattern = (r"[\u4e00-\u9fa5]{2,10}"
               r"(?:景区|风景区|公园|博物馆|纪念馆|寺|宫|园|塔|桥|长城|"
               r"胡同|大街|广场|大学|美术馆|艺术区)")
    suspects = []
    for m in re.finditer(pattern, text):
        word = m.group(0)
        for fake in _split_fake_mentions(word, real_names):
            if not _is_real_mention(fake, set(real_names)) and fake not in suspects:
                suspects.append(fake)

    return (len(suspects) == 0), suspects[:5]


def _is_real_mention(word: str, real_names: set) -> bool:
    """候选词是否指代真实站点（BUG-10 的核心判断）

    正则会把上下文字符一起抓进来，所以不能整词比对，按序尝试：
      1. 整词命中真实站点（含简称）
      2. 词里包含某个真实站点名（「游故宫博物院吧」包含「故宫」）
      3. 词的任意后缀命中真实站点名（「到达故宫」的后缀「故宫」）

    第 3 条故意偏宽松：漏报幻觉的代价（叙述多提一个词）远小于
    误报的代价（每条叙述都触发重写，重写还未必合格）。
    """
    if word in real_names:
        return True
    for r in real_names:
        if r in word:
            return True
    for k in range(2, len(word)):
        if word[-k:] in real_names:
            return True
    return False

ASSESS_PROMPT = """你是旅行规划助手。根据给出的行程，给出简短评估。

只返回 JSON，格式：
{"intensity":"低/中/高","strength":"整体强度一句话","suggestion":"一条最实用的建议"}

不要任何解释。"""


def _safe_narrative(itinerary_dict: dict, motivation: str) -> str:
    """确定性安全叙述（NarrativeFallback）：只用真实站点的 name/arrive/hours 与动机拼出，
    不包含任何模型自由生成的地点。"""
    it = itinerary_dict or {}
    stops = [s for s in (it.get("stops") or []) if (s or {}).get("name")]
    mot = (motivation or "").strip() or "你的出行需求"
    hours = it.get("hours")
    if not stops:
        return f"这条行程暂时没有可用站点，请调整时间或偏好后重新规划。你的动机是：{mot}。"

    parts = []
    for s in stops:
        seg = f"{s.get('arrive', '')} 到达 {s['name']}".strip()
        if s.get("hours") is not None:
            seg += f"（建议停留 {s['hours']} 小时）"
        parts.append(seg)
    route = "；".join(parts)
    total = f"，全程约 {hours} 小时" if hours not in (None, "") else ""
    return (f"考虑到你的动机「{mot}」，为你安排了 {len(stops)} 个站点{total}：{route}。"
            f"以上仅为行程中的真实站点信息，请按到达时间依次前往。")


def narrate(itinerary_dict: dict, motivation: str, llm=None,
            profile: dict = None) -> str:
    """生成行程叙述

    profile：完整画像（可选）。带上它能让叙述更贴合用户的具体约束，
    比如同伴是父母就少提"暴走"，提到人流少就强调安静。

    防幻觉与安全降级（002 US1 / C1）：
      1. 首次输出非空且校验通过 → 原样返回（1 次调用）；
      2. 首次为空或校验失败 → 最多重写 1 次；
      3. 重写合格 → 返回重写结果；重写为空/不合格/异常 → 返回确定性安全叙述，
         绝不返回已知含虚构地点的原文。
    """
    llm = llm or LLM()
    stops = itinerary_dict.get("stops", [])

    stops_desc = "\n".join(
        f"{s['arrive']} {s['name']}（{s['level']}，{s['district']}）"
        + (f"，人流指数 {s['crowd']:.0f}" if s.get("crowd") is not None else "")
        for s in itinerary_dict["stops"]
    )

    risks = "；".join(itinerary_dict.get("risks", [])) or "无明显风险"

    # 画像细节
    extra = ""
    if profile:
        bits = []
        if profile.get("companions"):
            bits.append(f"同伴：{profile['companions']}")
        if profile.get("pace"):
            bits.append(f"希望的节奏：{profile['pace']}")
        if profile.get("interests"):
            bits.append("兴趣：" + "、".join(profile["interests"][:4]))
        if profile.get("avoid"):
            bits.append("想避开：" + "、".join(profile["avoid"][:3]))
        if profile.get("secondary"):
            bits.append("次要动机：" + "、".join(profile["secondary"]))
        if bits:
            extra = "\n补充信息：" + "；".join(bits) + "\n"

    user = f"""旅行动机：{motivation}{extra}
行程时长：{itinerary_dict['hours']} 小时
总距离：{itinerary_dict['total_distance_km']} 公里

行程安排：
{stops_desc}

风险提示：{risks}

请把这条行程讲给用户听。"""

    def _acceptable(t: str) -> bool:
        if not t:
            return False
        ok, _ = _verify_narrative(t, stops)
        return ok

    try:
        text = (llm.chat([
            {"role": "system", "content": NARRATIVE_PROMPT},
            {"role": "user", "content": user},
        ], temperature=0.7) or "").strip()
    except Exception:
        text = ""

    if _acceptable(text):
        return text

    # 首次为空或校验失败：重写一次（附上可疑地点提示）
    if text:
        _, suspects = _verify_narrative(text, stops)
        retry_user = (user
                      + f"\n\n⚠️ 上一次回答里提到了不在行程中的地点："
                        f"{'、'.join(suspects)}。"
                        f"请重写，**只准提到上面列出的景点**。")
    else:
        retry_user = (user
                      + "\n\n⚠️ 上一次回答为空。请重写，**只准提到上面列出的景点**。")
    try:
        text2 = (llm.chat([
            {"role": "system", "content": NARRATIVE_PROMPT},
            {"role": "user", "content": retry_user},
        ], temperature=0.5) or "").strip()
    except Exception:
        text2 = ""
    if _acceptable(text2):
        return text2

    # 重写仍为空或不合格：返回确定性安全叙述，绝不返回已知含虚构地点的原文
    return _safe_narrative(itinerary_dict, motivation)


def assess(itinerary_dict: dict, llm=None) -> dict:
    """行程强度评估"""
    llm = llm or LLM()
    n = len(itinerary_dict["stops"])
    km = itinerary_dict["total_distance_km"]
    hours = itinerary_dict["hours"]

    user = (f"行程共 {n} 个景点，{hours} 小时，总距离 {km} 公里。"
            f"站点：{'、'.join(s['name'] for s in itinerary_dict['stops'])}")

    d = llm.json_chat([
        {"role": "system", "content": ASSESS_PROMPT},
        {"role": "user", "content": user},
    ])
    if isinstance(d, dict):
        return {
            "intensity": d.get("intensity", "中"),
            "strength": d.get("strength", ""),
            "suggestion": d.get("suggestion", ""),
        }
    return {"intensity": "中", "strength": "", "suggestion": ""}


EXPLAIN_PROMPT = """你是推荐解释助手。用户有明确的旅行动机，系统推荐了这些景点。

你的任务：为每个景点写一句推荐理由，说明它为什么契合用户动机。

要求：
1. 每条不超过 40 字
2. 结合动机，不要泛泛而谈
3. 如果已知人流数据，可以提及

只返回 JSON 数组，格式：["理由1","理由2",...]
不要任何解释。"""


def explain(pois: list, motivation: str, llm=None) -> list:
    """为一批景点生成可解释理由"""
    llm = llm or LLM()
    if not pois:
        return []

    lines = "\n".join(
        f"{i+1}. {p['name']}（{p.get('level','')}，{p.get('district','')}）"
        for i, p in enumerate(pois)
    )

    d = llm.json_chat([
        {"role": "system", "content": EXPLAIN_PROMPT},
        {"role": "user", "content": f"用户动机：{motivation}\n\n推荐景点：\n{lines}"},
    ])
    if isinstance(d, list):
        return [str(x) for x in d][:len(pois)]
    return [p.get("reasons", [""])[0] if p.get("reasons") else "" for p in pois]
