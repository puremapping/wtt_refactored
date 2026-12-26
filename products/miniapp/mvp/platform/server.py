#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""miniapp MVP — 平台侧：画像 → 结构化 context

⚠️ 这是 MVP 版平台服务，**不是生产代码**（见 README「真集成时要补什么」）。
它做三件事：
  1. 复用主项目 app/services/conversation/profile.py 的真实画像逻辑
     （占位词清洗、public_profile、profile_summary），不自己另造一套
  2. 提供 R1 账密登录（真的验密码）+ /api/context 导出
  3. **结构性不导出用户原话**：profile.summary 只留库内，出平台的只有结构化概括

真实集成时，端点应落在主项目里，数据取自 sessions.profile JSON，
token 换成与使用者身份绑定的正式实现。
"""
from __future__ import annotations

import json
import re
import secrets
import sqlite3
import sys
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# 复用共享纯逻辑（wtt_core，无 app.* 依赖）——不再 import 父项目私有符号
_ROOT = Path(__file__).resolve().parents[4]   # platform→mvp→miniapp→products→root
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
from wtt_core.profile import (  # noqa: E402
    LIST_FIELDS, MOTIVATIONS, PROFILE_FIELDS, profile_summary,
)
from wtt_core.auth import hash_password, verify_password  # noqa: E402

from fixtures import DEMO_USERS, DEMO_PASSWORD  # noqa: E402
from prompt_injection import (  # noqa: E402
    build_system_prompt, normalize_profile, select_guide_version,
)

app = FastAPI(title="wtt platform (MVP stub)", version="0.2")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # MVP 本地演示；生产必须收紧
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── 会话 token（MVP 内存实现）──
# 方案一「免密」：token 存小程序端 storage，所以 TTL 必须够长，
# 否则用户下次进来 token 已过期，免密形同虚设。
# 对齐主项目 auth.COOKIE_MAX_AGE（30 天），换个量级才能验证「下次免密」。
# ⚠️ 仍是内存实现：服务端重启后 token 失效，小程序端会静默退回账密 —— 这是
#    有意保留的降级演示，不是缺陷。生产应持久化、可撤销、绑真实身份、HTTPS。
_TOKENS: dict[str, dict] = {}
_TOKEN_TTL = 30 * 24 * 3600  # 30 天，与主项目 cookie 对齐

# 演示账号的密码 hash（运行时生成，不写进 fixtures 文件）
_PWD_HASH = hash_password(DEMO_PASSWORD)


class LoginBody(BaseModel):
    email: str
    password: str


@app.get("/api/auth/me")
def auth_me():
    """匿名态：模拟器的 wx.request 不带平台 cookie，这里如实返回未登录。

    ⚠️ 这正是为什么小程序必须有自己的登录（R1/R2/R3）：
       平台 cookie 跨不过小程序这一侧。
    """
    return {"user": None, "note": "小程序侧不携带平台 cookie，需走 /api/auth/login"}


@app.post("/api/auth/login")
def login(body: LoginBody):
    """R1：平台账密登录，签发会话 token。真的验密码。

    这是 MVP 的默认登录路径。R2（微信 code 换票据，一键绑定）需要
    绑定表与微信身份字段，属待定决策，本 MVP 不实现。
    """
    email = (body.email or "").strip().lower()
    user = DEMO_USERS.get(email)
    # 用 constant-time 校验；未知账号也走一次 verify，避免时序区分账号是否存在
    ok = verify_password(body.password or "", _PWD_HASH)
    if not user or not ok:
        raise HTTPException(401, "邮箱或密码不正确")

    session_id = secrets.token_urlsafe(16)
    token = issue_context_token(user["id"], session_id)
    return {
        "token": token, "session_id": session_id,
        "expires_in": _TOKEN_TTL,
        "user": {"id": user["id"], "email": email, "nickname": user["nickname"]},
    }


def _use_token(token: str) -> dict:
    rec = _TOKENS.get(token)
    if not rec:
        raise HTTPException(401, "登录已失效，请重新登录")
    if time.time() - rec["created_at"] > _TOKEN_TTL:
        _TOKENS.pop(token, None)
        raise HTTPException(401, "登录已过期，请重新登录")
    return rec


@app.get("/api/auth/verify")
def verify_token(token: str = Query(...)):
    """方案一的探活端点：小程序启动时拿本地存的 token 问平台「还有效吗」。

    ⚠️ 为什么不能拿 /api/context 当探活：那个端点会顺带把画像组装出来，
       小程序 onLoad 时调它等于没经用户确认就刷出讲解，语义和开销都不对。
    有效返回 {valid:true, user}，失效返回 {valid:false}（**不是 401**）——
    让小程序端静默退回账密框，不弹错误吓用户。
    """
    try:
        rec = _use_token(token)
    except HTTPException:
        return {"valid": False}
    user = next((u for u in DEMO_USERS.values()
                 if u["id"] == rec["user_id"]), None)
    if not user and rec.get("connect") is not None:
        user = {"id": rec["user_id"], "nickname": "游客"}
    if not user:
        return {"valid": False}
    return {
        "valid": True,
        "user": {"id": user["id"], "nickname": user["nickname"]},
        "expires_in": max(0, int(_TOKEN_TTL - (time.time() - rec["created_at"]))),
    }


# 只接受平台选项，不用关键词猜测一句自由文本是否属于原话。
# MVP 选项来自演示行程和画像，接入其他目的地时由平台提供相应的可信目录。
_DEMO = DEMO_USERS["wenhua@example.com"]
_PLACES = {s["name"] for s in _DEMO["itinerary"]["stops"]}
_CITIES = {"北京", "上海", "苏州", "成都", "杭州"}
_CATALOG = {
    "destination": _CITIES, "origin": _CITIES, "city": _CITIES,
    "primary": set(MOTIVATIONS), "secondary": set(MOTIVATIONS),
    "motivation": set(MOTIVATIONS),
    "companions": {"独自", "情侣", "父母", "朋友", "带娃"},
    "pace": {"紧凑", "适中", "松散"},
    "interests": set(_DEMO["profile"]["interests"]) | {"美食", "历史", "博物馆", "园林"},
    "avoid": set(_DEMO["profile"]["avoid"]) | {"拥挤", "爬山"},
    "must_see": _PLACES, "name": _PLACES,
    "district": {s["district"] for s in _DEMO["itinerary"]["stops"]},
    "risks": {"人流较多", "交通耗时较长", "整体强度适中，未发现明显风险"},
}
_PROFILE_KEYS = set(PROFILE_FIELDS) - {"summary"}
_PLAN_KEYS = {"city", "motivation", "hours", "stops", "total_distance_km", "risks"}
_STOP_KEYS = {"order", "name", "district", "arrive", "duration_min", "lon", "lat"}


def _valid_field(key, value, catalog):
    if key in {"hours", "primary_intensity", "duration_min"}:
        upper = {"hours": 12, "primary_intensity": 5, "duration_min": 1440}[key]
        return type(value) is int and 1 <= value <= upper
    if key in {"total_distance_km", "lon", "lat"}:
        low, high = {"total_distance_km": (0, 40075), "lon": (-180, 180),
                     "lat": (-90, 90)}[key]
        return type(value) in (float, int) and low <= value <= high
    if key == "arrive":
        return isinstance(value, str) and bool(re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value))
    if key in LIST_FIELDS or key == "risks":
        return (isinstance(value, list) and len(value) <= (2 if key == "secondary" else 50)
                and all(isinstance(v, str) and v in catalog[key] for v in value)
                and len(set(value)) == len(value))
    return isinstance(value, str) and value in catalog[key]


def _project(profile, itinerary, catalog):
    """嵌套对象逐层投影。写入要求投影无损，读取旧记录时丢弃非结构化内容。"""
    def fields(raw, keys):
        if not isinstance(raw, dict):
            return {}
        return {k: v for k, v in raw.items() if k in keys and _valid_field(k, v, catalog)}

    safe_profile = fields(profile, _PROFILE_KEYS)
    plan = fields(itinerary, _PLAN_KEYS - {"stops"})
    if isinstance(itinerary, dict) and isinstance(itinerary.get("stops"), list):
        stops = []
        for i, stop in enumerate(itinerary["stops"], 1):
            safe = fields(stop, _STOP_KEYS - {"order"})
            if "name" not in safe or type(stop.get("order")) is not int or stop["order"] != i:
                break
            stops.append({"order": i, **safe})
        else:
            plan["stops"] = stops
    return safe_profile, plan


def issue_context_token(user_id, session_id, *, connect=None, catalog=None):
    """仅供可信平台签发。主平台传入事务连接工厂，演示登录仅能写自己的内存上下文。"""
    token = secrets.token_urlsafe(24)
    _TOKENS[token] = dict(user_id=user_id, session_id=session_id, created_at=time.time(),
                          scope="miniapp_context", connect=connect, catalog=catalog or _CATALOG)
    return token


def _save_context(rec, profile, itinerary):
    connect = rec.get("connect")
    if connect is None:
        rec["snapshot"] = (profile, itinerary)
        return

    # 整体替换画像，省略的旧键也随之清除。保留同级 messages、turn、ready。
    # 在一个有归属条件的 UPDATE 中写入两个结构，不经 Python 读取任何对话原文。
    with connect() as conn:
        data = json.dumps(profile, ensure_ascii=False)
        result = conn.execute("""
            UPDATE sessions SET
                profile=json_set(profile, '$.profile', json(?)),
                motivations=json(?),
                itinerary=?
            WHERE id=? AND user_id=? AND json_type(profile)='object'
        """, (data, data, json.dumps(itinerary, ensure_ascii=False),
              rec["session_id"], rec["user_id"]))
        if result.rowcount != 1:
            raise HTTPException(404, "会话不存在或无权限")


@app.post("/api/context")
async def inject_context(request: Request, token: str = ""):
    """提交当前登录会话的完整结构化画像和行程，错误响应不回显请求值。"""
    rec = _use_token(token)
    if not rec.get("session_id"):
        raise HTTPException(401, "令牌未绑定会话，请重新登录")
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError
        if body.get("user_id", rec["user_id"]) != rec["user_id"]:
            raise HTTPException(403, "不能写入其他用户")
        if "session_id" not in body:
            raise ValueError
        if body["session_id"] != rec["session_id"]:
            raise HTTPException(404, "会话不存在或无权限")
        if set(body) - {"session_id", "user_id", "profile", "itinerary"}:
            raise ValueError
        raw = body.get("profile"), body.get("itinerary")
        profile, plan = _project(*raw, rec.get("catalog", _CATALOG))
        if (not profile or not plan.get("stops") or len(plan["stops"]) > 50
                or (profile, plan) != raw):
            raise ValueError
        _save_context(rec, profile, plan)
    except HTTPException:
        raise
    except (ValueError, TypeError, RecursionError, sqlite3.Error):
        raise HTTPException(400, "画像或行程无效，无法注入会话") from None
    return {"profile": profile, "itinerary": plan}


def _read_context(rec, user):
    connect = rec.get("connect")
    catalog = rec.get("catalog", _CATALOG)
    if connect is not None:
        with connect() as conn:
            row = conn.execute(
                "SELECT json_extract(profile, '$.profile'), itinerary FROM sessions "
                "WHERE id=? AND user_id=?", (rec["session_id"], rec["user_id"])).fetchone()
        if not row:
            raise HTTPException(404, "会话不存在或无权限")
        return _project(json.loads(row[0] or "{}"), json.loads(row[1] or "{}"), catalog)
    if "snapshot" in rec:
        return rec["snapshot"]
    return _project(normalize_profile(user["profile"]), user.get("itinerary"), catalog)


@app.get("/api/context")
def get_context(token: str = Query(...)):
    """画像 + 行程 → 结构化 context（G1 缺口的 MVP 实现）。

    ⚠️ D1 已定（阿哲 2026-11-13）：**不留原话，只导出概括**。
       - 旧画像中的 `profile.summary` 可能包含原话，**绝不出现在响应里**
       - 出平台的只有结构化字段 + 由它们拼出的概括（`profile_summary`）
       - 没有开关、没有 query 参数可以把它打开 —— 这是结构性约束，不是选项
    """
    rec = _use_token(token)
    user = next((u for u in DEMO_USERS.values() if u["id"] == rec["user_id"]), None)
    if not user and rec.get("connect") is None:
        raise HTTPException(401, "登录已失效，请重新登录")
    user = user or {"id": rec["user_id"], "nickname": "游客"}
    profile, itinerary = _read_context(rec, user)

    # 概括 = 结构化字段拼接（profile_summary 只处理固定字段，不含自由文本）
    # 传的是已规范化、已剥离 summary 的 profile —— 防御性写法：将来函数改了也不会泄漏原话
    abstract = profile_summary(profile)

    version = select_guide_version(profile)
    prompt = build_system_prompt(profile, version, abstract=abstract)

    return {
        "schema": "wtt.context/v0.2",
        "user": {"id": user["id"], "nickname": user["nickname"]},
        "profile": profile,
        "profile_fields": list(PROFILE_FIELDS.keys()),
        "abstract": abstract,
        "guide_version": version,
        "injected_system_prompt": prompt,
        "known_fields": sorted(profile.keys()),
        "unknown_fields": sorted(set(PROFILE_FIELDS) - set(profile) - {"summary"}),
        "itinerary": itinerary,
        "caveats": [
            "MVP：上下文按登录会话隔离",
            "D1 已定：响应中不含 profile.summary（用户原话），只有结构化概括 abstract",
            "MVP：token 内存实现，生产须绑定真实身份并持久化",
            "injected_system_prompt 是真实组装结果；讲解正文来自预置知识库，未调 LLM",
        ],
    }


@app.get("/api/demo-users")
def demo_users():
    """给小程序端的演示账号列表（只给 email，不给密码）。"""
    return {
        "users": [
            {"email": email, "nickname": u["nickname"], "hint": u["hint"]}
            for email, u in DEMO_USERS.items()
        ],
        "note": "演示账号，密码见 mvp/README.md",
    }


@app.get("/health")
def health():
    return {"ok": True, "tokens_issued": len(_TOKENS)}


if __name__ == "__main__":
    import uvicorn
    # 8100 是主项目 wtt_refactored 的默认端口，MVP 不占它，避免顶掉演示网站
    uvicorn.run(app, host="127.0.0.1", port=8101, log_level="info")
