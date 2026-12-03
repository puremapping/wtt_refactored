#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一对话 session：探询 → 选点 → 排路线，全在一个 session 里。

内存态，探针够用（进程重启即清空，与匿名会话政策一致）。
"""
import re
import uuid

SESSIONS = {}


def get_or_create(sid=None):
    """取或建 session。返回 (sid, state)。"""
    if sid and sid in SESSIONS:
        return sid, SESSIONS[sid]
    sid = sid or uuid.uuid4().hex[:10]
    SESSIONS[sid] = {
        "selected": [],   # 用户点「要这个」的景点（标准名）
        "rejected": [],   # 用户点「换一个」的景点
        "asked": [],      # 推荐过但还没表态的
        "heard": [],      # 累积的画像关键词（跨轮，防重复提问）
        "turns": 0,       # 对话轮数（只做统计，不用于强制转选点）
        "phase": "explore",
    }
    return sid, SESSIONS[sid]


# 画像维度判据：这些词命中即视为该维度已收集
#
# ★ 收紧原则（实测踩过）：关键词命中 ≠ 用户答了这一项。
#   泛词（散心/放松/逛逛）会同时命中兴趣、节奏、目的地三个维度，
#   一轮就把画像标成 4/7 → 直接进选点 → 探询被跳过。
#   所以：动机/兴趣/节奏/避开 只认**明确表达**；同伴/时长/目的地 认具体词。
DIMENSION_HINTS = {
    # 目的地：只认**具体地名**。"海边/山里/古镇"是玩法偏好，不是确定目的地——
    #   实测踩过：用户点「想去海边」就被标成目的地已定，2/7 直接触发选点。
    "目的地": ("北京", "成都", "上海", "广州", "深圳", "杭州", "西安", "南京",
              "重庆", "武汉", "天津", "苏州", "厦门", "青岛", "云南", "海南",
              "西藏", "新疆", "日本", "泰国", "韩国", "欧洲", "美国"),
    # 同伴：认明确的关系/人数词
    "同伴": ("一个人", "独自", "自己", "伴侣", "对象", "女朋友", "男朋友",
             "老婆", "老公", "爸妈", "父母", "老人", "孩子", "娃", "朋友",
             "同事", "家人", "情侣", "同学", "全家"),
    # 时长：中文量词 + 正则匹配阿拉伯数字时长（「4-5天」「3天」）
    "时长": ("小时", "半天", "一天", "两天", "三天", "几天", "周末", "假期",
             "上午", "下午", "晚上", "一日", "两日", "三日"),
    # 节奏：要明确的快慢说法（"散心/放松"不算）
    "节奏": ("走不快", "快点", "紧凑", "慢慢", "悠闲", "不赶", "赶时间",
             "轻松走", "悠闲逛"),
    # 兴趣：玩法偏好/主题词（"海边/山里/古镇"归这里，不算确定目的地）
    "兴趣": ("历史", "古迹", "文化", "博物馆", "美食", "小吃", "自然", "风景",
             "公园", "拍照", "购物", "寺庙", "长城", "园林", "建筑",
             "海边", "山里", "古镇", "爬山", "徒步"),
    # 避开：要明确的否定表达
    "避开": ("不要", "不想", "别去", "避开", "不喜", "害怕", "人多", "排队",
             "室内", "爬山"),
}

DIMENSION_ORDER = ["动机", "目的地", "同伴", "时长", "节奏", "兴趣", "避开"]

# 部分维度需要正则（关键词表覆盖不了阿拉伯数字等变体）
# ★ 实测「4-5天」「3天」用关键词表永远匹配不上 → 时长反复问、进度不动。
DIMENSION_PATTERNS = {
    "时长": re.compile(r"\d+\s*[-~到至]?\s*\d*\s*[天日周]|半[天日]|\d+\s*小时"),
}


def _dim_hit(dim, text):
    """某维度是否在文本里被明确表达（关键词 或 正则）。"""
    if any(h in text for h in DIMENSION_HINTS.get(dim, ())):
        return True
    pat = DIMENSION_PATTERNS.get(dim)
    return bool(pat and pat.search(text))

# 选点的**必要信息**：出行程真正缺不了的三项。
# ★ 阿哲的原则：选点的前提是必要信息收集完毕。任意 2 项 done 就推景点是错的
#   （点个「想去海边」就 2/7 → 立刻推奥林匹克公园，实测踩过）。
#   动机不计入核心：它靠"有 heard 就算"判定，太松，不能当必要条件。
CORE_DIMENSIONS = ("目的地", "同伴", "时长")


def profile_status(st):
    """每个维度当前状态：done（已收集）/ todo（待收集）。

    用于右侧栏「信息进度」清单与模型摘要：让用户知道还要被问多久。
    """
    blob = "、".join(st.get("heard") or [])
    status = {}
    for dim in DIMENSION_ORDER:
        if dim == "动机":
            # 有 heard 即认为聊出了动机线索（现状口径，宽松）
            status[dim] = "done" if st.get("heard") else "todo"
        else:
            status[dim] = "done" if _dim_hit(dim, blob) else "todo"
    return status


def profile_readiness(st):
    """画像充分度：**核心三项（目的地+同伴+时长）全部收集**才算够。

    返回 (ready, 已知维度列表, 缺失维度列表)。
    ★ 判据是必要信息是否齐全，不是对话轮数，也不是"任意 2 项"。
      UI 卡片是为让用户低成本多答几轮；但没收集够就推景点，等于没问就猜。
    """
    status = profile_status(st)
    known = [d for d, s in status.items() if s == "done"]
    missing = [d for d, s in status.items() if s == "todo"]
    core_done = all(status[d] == "done" for d in CORE_DIMENSIONS)
    return core_done, known, missing


def add(st, bucket, value):
    """把 value 加进某个列表（去重，保序）。"""
    if value and value not in st[bucket]:
        st[bucket].append(value)


def collect_from_text(st, text):
    """从用户原始输入里回收画像关键词（点选选项或自由输入都走这里）。

    ★ 现状 harvest_heard 只从上一轮卡片的 heard 回收——用户若自由输入
      （不走卡片选项），维度永远不会标记 done，进度栏就不动。这里直接
      用 DIMENSION_HINTS 抓关键词，让进度随真实回答实时前进。

    heard 里存的是**命中的提示词**（如「爸妈」「北京」「两天」），不是整句原话——
    维度判定靠它，模型摘要读到的也是这些关键词。
    """
    text = (text or "").strip()
    added = 0
    for dim in DIMENSION_HINTS:
        # 关键词命中：存命中词
        for h in DIMENSION_HINTS[dim]:
            if h in text:
                if h not in st["heard"]:
                    st["heard"].append(h)
                    added += 1
        # 正则命中（如「4-5天」）：存匹配到的片段本身
        pat = DIMENSION_PATTERNS.get(dim)
        if pat:
            for m in pat.finditer(text):
                frag = m.group(0).strip()
                if frag and frag not in st["heard"]:
                    st["heard"].append(frag)
                    added += 1
    return added


def summary(st):
    """给模型看的 session 摘要（已选/已拒/已确认 + 画像充分度）。"""
    bits = []
    ready, known, missing = profile_readiness(st)
    if st["selected"]:
        bits.append(f"用户已经选了 {len(st['selected'])} 个点，现在在选点阶段，继续推荐新景点。")
        bits.append("已选景点：" + "、".join(st["selected"]) + "。")
    if st["rejected"]:
        bits.append("用户明确不要：" + "、".join(st["rejected"]) + "。")
    if st["heard"]:
        bits.append("此前已确认：" + "、".join(st["heard"]) + "。")
    if ready:
        bits.append("画像已经够充分（" + "、".join(known) + "都已知），可以推荐景点了。")
    elif missing:
        bits.append("画像还缺：" + "、".join(missing) + "。继续用 MotiveCheck 低成本补问。")
    return "\n".join(bits)
