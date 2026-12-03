#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图源：从 Wikimedia Commons 查景区真图，附到 MotiveCheck 的选项上。

纪律（对应项目红线「数据诚实、注明来源」）：
  - 图由服务端查，模型不输出 URL（防幻觉链接）
  - URL 白名单：只接受 thumb.wikimedia.org / upload.wikimedia.org
  - 每张图带 author + license + source，界面展示署名
  - 失败/无结果 → 退回纯文字选项，不崩
  - 进程内缓存，避免每轮重复查 Commons
"""
import html
import json
import re
import urllib.parse
import urllib.request

API = "https://commons.wikimedia.org/w/api.php"
UA = "wtt-genui-probe/0.2 (research; contact: local)"
ALLOWED_HOSTS = ("thumb.wikimedia.org", "upload.wikimedia.org")

# 中文景点名 → Commons 英文检索词
# ⚠️ 必须覆盖 spots.NAMES 全部（测试 test_every_spot_has_photo_query 会查）
NAME_TO_QUERY = {
    "天坛": "Temple of Heaven Beijing",
    "故宫": "Forbidden City Beijing",
    "颐和园": "Summer Palace Beijing",
    "八达岭长城": "Great Wall of China Badaling",
    "慕田峪长城": "Mutianyu Great Wall",
    "圆明园": "Old Summer Palace Beijing",
    "景山": "Jingshan Park Beijing",
    "恭王府": "Prince Gong Mansion Beijing",
    "明十三陵": "Ming Tombs Beijing",
    "北海公园": "Beihai Park Beijing",
    "北京奥林匹克公园": "Beijing Olympic Park",
    "前门大街": "Qianmen Street Beijing",
    "大运河": "Grand Canal Beijing Tongzhou",
}

_cache = {}          # 景点名 → image dict 或 None（None 也缓存，避免反复查失败的）
_TAG_RE = re.compile(r"<[^>]+>")


def _clean(text):
    if not text:
        return ""
    return html.unescape(_TAG_RE.sub("", str(text))).strip()


def _allowed(url):
    try:
        host = urllib.parse.urlparse(url).hostname or ""
    except Exception:
        return False
    return host in ALLOWED_HOSTS


def lookup_image(name):
    """查一张景区图。返回 {url, author, license, source} 或 None。"""
    if name in _cache:
        return _cache[name]
    query = NAME_TO_QUERY.get(name)
    if not query:
        _cache[name] = None
        return None

    params = urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": query,
        "gsrnamespace": 6, "gsrlimit": 5, "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": 480, "format": "json",
    })
    try:
        req = urllib.request.Request(API + "?" + params, headers={"User-Agent": UA})
        data = json.loads(urllib.request.urlopen(req, timeout=15).read())
        pages = data.get("query", {}).get("pages", {})
        # 优先 CC0，其次任意有缩略图的
        best = None
        for p in pages.values():
            info = (p.get("imageinfo") or [{}])[0]
            url = info.get("thumburl")
            if not url or not _allowed(url):
                continue
            meta = info.get("extmetadata", {})
            lic = _clean(meta.get("LicenseShortName", {}).get("value")) or "未知授权"
            author = _clean(meta.get("Artist", {}).get("value")) or "未署名"
            cand = {
                "url": url, "author": author[:60], "license": lic,
                "source": info.get("descriptionurl", ""),
            }
            if "cc0" in lic.lower() or "public domain" in lic.lower():
                best = cand
                break
            if best is None:
                best = cand
        _cache[name] = best
        return best
    except Exception:
        _cache[name] = None
        return None


def _image_for(label):
    """给一个文本标签找图：命中景点名就查图，否则 None。"""
    for name in NAME_TO_QUERY:
        if name in label:
            return lookup_image(name)
    return None


def attach_images(ui):
    """给 UI 卡里命中景点名的内容附上图片（原地修改）。

    - MotiveCheck: options 里的字符串 → {"label", "image"}
    - ItineraryCard: stops 里每个站点 → 加 image 字段
    未命中景点的内容保持不变；图片失败一律退回纯文字，不崩。
    """
    if not isinstance(ui, dict):
        return ui
    props = ui.get("props") or {}
    comp = ui.get("component")

    if comp == "MotiveCheck":
        opts = props.get("options") or []
        new_opts = []
        for o in opts:
            label = o if isinstance(o, str) else (o.get("label") or "")
            img = _image_for(label)
            if img:
                new_opts.append({"label": label, "image": img})
            else:
                new_opts.append(o)
        props["options"] = new_opts

    elif comp == "ItineraryCard":
        for stop in (props.get("stops") or []):
            name = stop.get("name", "") if isinstance(stop, dict) else ""
            img = _image_for(name)
            if img:
                stop["image"] = img

    elif comp == "SpotCandidate":
        name = props.get("name", "")
        img = _image_for(name)
        if img:
            props["image"] = img

    return ui
