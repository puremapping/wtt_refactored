#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
城市注册表 —— 把「哪个城市」从代码里抽出来

背景（2026-10-15 阿哲定）：
  原实现把「北京」「212 个景区」「16 个区名」硬编码在 conversation.py 里，
  加第二座城市要改代码。现在改为从数据库读城市配置。

设计原则：
  - **城市列表来自数据库**（attractions.city 的 distinct 值），不写死在代码里
  - **区名也来自数据库**（该城市下的 district 值），不维护第二份真相
  - 代码里只保留「当前支持哪些城市」这一层，且是从库算出来的

⚠️ 数据库里没有 city 字段时的行为：
   视为单城市模式（全部数据归到 DEFAULT_CITY），保持向后兼容。
"""
import re
from typing import Optional

from app.core.db import connect

# 单城市模式下的默认城市名（老库没有 city 字段时用）
DEFAULT_CITY = "北京"

# 进程内缓存（城市列表变化不频繁，避免每轮对话都查库）
_cache: dict = {}


def _has_city_column() -> bool:
    key = "_has_city_col"
    if key not in _cache:
        with connect() as conn:
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(attractions)")}
        _cache[key] = "city" in cols
    return _cache[key]


def invalidate():
    """数据变更后清缓存"""
    _cache.clear()


def list_cities() -> list:
    """当前数据覆盖的城市列表（从库算，不写死）

    返回：[{"city": "北京", "count": 212, "districts": ["东城区", ...]}, ...]
    """
    if "cities" in _cache:
        return _cache["cities"]

    with connect() as conn:
        if _has_city_column():
            rows = conn.execute(
                "SELECT city, COUNT(*) AS n FROM attractions "
                "WHERE city IS NOT NULL AND city != '' "
                "GROUP BY city ORDER BY n DESC").fetchall()
        else:
            rows = [{"city": DEFAULT_CITY,
                     "n": conn.execute("SELECT COUNT(*) FROM attractions").fetchone()[0]}]

        out = []
        for r in rows:
            city = r["city"]
            if _has_city_column():
                drows = conn.execute(
                    "SELECT DISTINCT district FROM attractions "
                    "WHERE city=? AND district IS NOT NULL AND district != ''",
                    (city,)).fetchall()
            else:
                drows = conn.execute(
                    "SELECT DISTINCT district FROM attractions "
                    "WHERE district IS NOT NULL AND district != ''").fetchall()
            out.append({
                "city": city,
                "count": r["n"],
                "districts": [d["district"] for d in drows],
            })

    _cache["cities"] = out
    return out


def city_names() -> list:
    return [c["city"] for c in list_cities()]


def total_count() -> int:
    return sum(c["count"] for c in list_cities())


def _districts_of(city: str) -> list:
    for c in list_cities():
        if c["city"] == city:
            return c["districts"]
    return []


def resolve_city(dest: str) -> Optional[str]:
    """把用户说的目的地解析成「数据里存在的城市」

    返回城市名；无法匹配返回 None。

    匹配顺序：
      1. 完全等于某城市名          「北京」→ 北京
      2. 城市名出现在文本里         「去北京玩」→ 北京
      3. 命中了某城市的区名         「朝阳区」→ 北京（多城同名区/同简称歧义时返回 None）
      4. 特殊别名                   「首都」「京」→ 北京（见 CITY_ALIASES）

    ⚠️ 占位词（「未知」等）由调用方先清洗，这里不处理。
    """
    if not dest:
        return None
    d = str(dest).strip()
    if not d:
        return None

    cities = city_names()

    # 1. 完全匹配
    if d in cities:
        return d

    # 2. 城市名包含在文本里（长的优先，避免「南京」被「京」误匹配）
    for c in sorted(cities, key=len, reverse=True):
        if c in d:
            return c

    # 3. 区名匹配（多城同名区/同简称歧义返回 None，不猜首命中城市）
    matched_cities = set()
    for c in list_cities():
        for dist in c["districts"]:
            # 去掉「区/县」后缀再比，兼容用户说「朝阳」而非「朝阳区」
            short = dist.rstrip("区县市")
            if dist in d or (short and short in d):
                matched_cities.add(c["city"])
                break
    if len(matched_cities) == 1:
        return next(iter(matched_cities))
    if len(matched_cities) >= 2:
        return None

    # 4. 别名
    for alias, city in CITY_ALIASES.items():
        if alias in d and city in cities:
            return city

    return None


# 城市别名（不含单字，避免误匹配）
CITY_ALIASES = {
    "首都": "北京",
    "帝都": "北京",
}


def supported_description() -> str:
    """给 prompt 用的一句话描述当前数据覆盖

    例：「北京（212 个景区）」
    例：「北京（212 个景区）、成都（89 个景区）」
    """
    cs = list_cities()
    if not cs:
        return "（暂无数据）"
    return "、".join(f"{c['city']}（{c['count']} 个景区）" for c in cs)


def is_supported(dest: str) -> bool:
    """目的地是否在数据覆盖范围内

    ⚠️ 空值/占位词视为「未指定」→ True（不是「不支持」）
       这一点由调用方用 _clean_field_value 先清洗后传入。
    """
    if not dest:
        return True
    return resolve_city(dest) is not None


# ---------------------------------------------------------------------------
# 013 US2（T-U2B）：全国粗粒度名录与演示城市细粒度资料的分层访问
#
# 分层口径（data-model.md §3）：
#   - national_coarse：全国粗粒度静态名录，坐标/开放窗口/票价可空，不虚构
#   - city_fine：北京/成都/上海等演示城市细粒度资料
# 载体与限制（如实声明）：
#   granularity / opening_window / ticket_info / indoor_outdoor 暂无独立 DB 列，
#   沿用 attractions.context 文本载体（city_pack.import_ordinary_places 写入
#   「层级X；开放窗口X；票价X；室内外X；来源X；采集时间X」标记），此处解析读取；
#   无标记的历史景区包数据 granularity 返回 None（不猜测层级），缺失字段进
#   missing_fields，不冒充实时开放状态与实时票价。
# 所有查询一律以 (name, city) 组合为键，跨城同名零串数据。
# ---------------------------------------------------------------------------

NATIONAL_COARSE = "national_coarse"
CITY_FINE = "city_fine"
GRANULARITIES = frozenset({NATIONAL_COARSE, CITY_FINE})
_DETAIL_FIELDS = ("lon", "lat", "opening_window", "ticket_info", "indoor_outdoor")
_MISSING_MARKERS = frozenset({"缺失", "暂无来源记录", "暂无采集时间", ""})
_PLACE_SELECT = (
    "SELECT name, city, district, level, address, lon, lat, ticket_free, "
    "price_high, price_low, context FROM attractions"
)


def _context_field(context, label):
    """从 context 文本解析单个标记值；缺失标记统一返回 None。"""
    if not context:
        return None
    match = re.search(re.escape(label) + r"([^；]*)", str(context))
    if match is None:
        return None
    value = match.group(1).strip().rstrip("。")
    return None if value in _MISSING_MARKERS else value


def _place_from_row(row) -> dict:
    """把 attractions 行转成如实标注缺失字段的分层地点资料。"""
    context = row["context"] or ""
    granularity = _context_field(context, "层级")
    if granularity not in GRANULARITIES:
        granularity = None
    place = {
        "name": row["name"],
        "city": row["city"],
        "district": row["district"],
        "level": row["level"],
        "address": row["address"],
        "lon": row["lon"],
        "lat": row["lat"],
        "ticket_free": row["ticket_free"],
        "price_high": row["price_high"],
        "price_low": row["price_low"],
        "place_kind": None,
        "granularity": granularity,
        "opening_window": _context_field(context, "开放窗口"),
        "ticket_info": _context_field(context, "票价"),
        "indoor_outdoor": _context_field(context, "室内外"),
        "source": _context_field(context, "来源"),
        "collected_at": _context_field(context, "采集时间"),
    }
    kind_match = re.search(r"，(scenic|ordinary)地点", str(context))
    place["place_kind"] = kind_match.group(1) if kind_match else None
    place["missing_fields"] = [f for f in _DETAIL_FIELDS if place[f] is None]
    return place


def get_place(name: str, city: str, conn=None) -> Optional[dict]:
    """按 (名称, 城市) 精确读取单条地点资料；跨城同名只返回指定城市那条。"""
    sql = _PLACE_SELECT + " WHERE name=? AND city=?"
    if conn is not None:
        row = conn.execute(sql, (name, city)).fetchone()
    else:
        with connect() as own_conn:
            row = own_conn.execute(sql, (name, city)).fetchone()
    return _place_from_row(row) if row is not None else None


def list_places(city: str, *, granularity: Optional[str] = None, conn=None) -> list:
    """读取指定城市的地点资料；可选按粗/细粒度过滤，绝不跨城混查。

    granularity=None 返回该城市全部层级；传入 national_coarse / city_fine 时
    仅返回 context 中显式标记为该层级的地点，未标记的历史数据不猜测、不混入。
    """
    if granularity is not None and granularity not in GRANULARITIES:
        raise ValueError(f"未知 granularity: {granularity!r}")
    sql = _PLACE_SELECT + " WHERE city=? ORDER BY name"
    if conn is not None:
        rows = conn.execute(sql, (city,)).fetchall()
    else:
        with connect() as own_conn:
            rows = own_conn.execute(sql, (city,)).fetchall()
    places = [_place_from_row(r) for r in rows]
    if granularity is not None:
        places = [p for p in places if p["granularity"] == granularity]
    return places


def find_places_by_name(name: str, conn=None) -> list:
    """按名称列出各城市的同名单条资料；每条自带 city，按 (name, city) 隔离。"""
    sql = _PLACE_SELECT + " WHERE name=? ORDER BY city"
    if conn is not None:
        rows = conn.execute(sql, (name,)).fetchall()
    else:
        with connect() as own_conn:
            rows = own_conn.execute(sql, (name,)).fetchall()
    return [_place_from_row(r) for r in rows]


def granularity_summary(city: str, conn=None) -> dict:
    """某城市的粗/细粒度分层计数；无标记的历史数据单独计入 unmarked。"""
    places = list_places(city, conn=conn)
    return {
        "city": city,
        "total": len(places),
        CITY_FINE: sum(1 for p in places if p["granularity"] == CITY_FINE),
        NATIONAL_COARSE: sum(1 for p in places if p["granularity"] == NATIONAL_COARSE),
        "unmarked": sum(1 for p in places if p["granularity"] is None),
    }


def data_gap_note(city: str, conn=None) -> str:
    """非演示城市/粗粒度数据的诚实缺口说明，不虚构坐标、票价或实时信息。"""
    places = list_places(city, conn=conn)
    if not places:
        return f"{city}：暂无城市资料，不虚构地点、坐标或票价。"
    summary = granularity_summary(city, conn=conn)
    counts = {
        field: sum(1 for p in places if field in p["missing_fields"])
        for field in _DETAIL_FIELDS
    }
    gaps = "、".join(f"{field} 缺失 {n} 处" for field, n in counts.items() if n)
    gap_text = f"；{gaps}" if gaps else ""
    return (
        f"{city}：共 {summary['total']} 处地点"
        f"（细粒度 {summary[CITY_FINE]} 处、全国粗粒度 {summary[NATIONAL_COARSE]} 处、"
        f"未标注层级 {summary['unmarked']} 处）{gap_text}；"
        "缺失字段如实标注，不虚构坐标、票价或实时信息；"
        "开放窗口与票价仅为采集时静态资料，不代表实时状态。"
    )

