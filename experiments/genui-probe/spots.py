#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""景区名录（带坐标）+ 串线算法 —— 供「先选点、后串线」用。

独立探针自带，不复制主项目代码。坐标是北京真实景区近似值，
只用于「按地理最近邻串线」，不是导航级精度。
"""
import math

# name -> {lon, lat, brief}
SPOTS = {
    "故宫博物院": {"lon": 116.397, "lat": 39.918, "brief": "皇城经典，明清宫殿"},
    "天坛公园": {"lon": 116.410, "lat": 39.882, "brief": "祭天古建，林地开阔"},
    "景山公园": {"lon": 116.394, "lat": 39.925, "brief": "俯瞰故宫，平路可登"},
    "颐和园": {"lon": 116.275, "lat": 39.999, "brief": "皇家园林，湖景为主"},
    "圆明园遗址公园景区": {"lon": 116.298, "lat": 40.008, "brief": "遗址园林，树荫多"},
    "恭王府景区": {"lon": 116.383, "lat": 39.940, "brief": "王府宅院，规模适中"},
    "八达岭长城景区": {"lon": 116.016, "lat": 40.356, "brief": "标志性长城，需爬坡"},
    "慕田峪长城景区": {"lon": 116.573, "lat": 40.432, "brief": "长城景观，相对清静"},
    "明十三陵景区": {"lon": 116.243, "lat": 40.293, "brief": "皇陵建筑群，开阔"},
    "北京奥林匹克公园": {"lon": 116.390, "lat": 40.013, "brief": "现代地标，平路好走"},
    "前门大街景区": {"lon": 116.396, "lat": 39.899, "brief": "老街逛吃，平路"},
    "北海公园": {"lon": 116.387, "lat": 39.929, "brief": "皇家园林，湖景"},
    "北京（通州）大运河文化旅游景区": {"lon": 116.658, "lat": 39.902, "brief": "运河文化，开阔"},
}

NAMES = list(SPOTS.keys())


def haversine(lon1, lat1, lon2, lat2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def resolve(name):
    """把模型给的名字解析成名录里的标准名；解析不出返回 None（防幻觉）。"""
    if name in SPOTS:
        return name
    for n in NAMES:
        if n in name or name in n:
            return n
    return None


def route(selected, hours=6):
    """把选中的景点按最近邻串成路线，带到达时间与距离。

    确定性算法，不靠模型排序。返回 list[{order,name,arrive,dist_km,lon,lat}]。
    """
    pts = [resolve(n) for n in (selected or [])]
    pts = [p for p in pts if p]
    if not pts:
        return [], 0.0
    # 去重保序
    seen, uniq = set(), []
    for p in pts:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    if not uniq:
        return [], 0.0

    # 最近邻串线：从第一个点出发，每次取离当前最近的未访问点
    ordered = [uniq[0]]
    rest = set(uniq[1:])
    cur = uniq[0]
    while rest:
        nxt = min(rest, key=lambda n: haversine(
            SPOTS[cur]["lon"], SPOTS[cur]["lat"], SPOTS[n]["lon"], SPOTS[n]["lat"]))
        ordered.append(nxt)
        rest.discard(nxt)
        cur = nxt

    # 时间线：9:00 出发，每站 75 分钟，车程按 3 min/km 直线估算
    clock = 9 * 60
    total_km = 0.0
    out = []
    prev = None
    for i, name in enumerate(ordered):
        add_km = 0.0
        if prev:
            add_km = haversine(SPOTS[prev]["lon"], SPOTS[prev]["lat"],
                               SPOTS[name]["lon"], SPOTS[name]["lat"]) / 1000
        total_km += add_km
        clock += int(add_km * 3)
        hh, mm = divmod(clock, 60)
        out.append({"order": i + 1, "name": name,
                    "arrive": f"{hh:02d}:{mm:02d}", "dist_km": round(add_km, 1),
                    "lon": SPOTS[name]["lon"], "lat": SPOTS[name]["lat"]})
        clock += 75
        prev = name
    return out, round(total_km, 1)
