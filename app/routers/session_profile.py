#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会话清单路由（005 · contracts K1/K2/K4/K5 / data-model §2/§4/§5）

  - `GET /api/session/{sid}/known-info`：返回 KnownInfoView（已获知信息分组 +
    待补缺口），只读、零 LLM。
  - `POST /api/session/{sid}/corrections`：确定性纠正/撤回当前会话画像，
    整批原子校验、零额外 LLM；不追加 messages/tool_calls、不生成行程。

归属边界（K5 / research R4）：
  - 匿名（未登录）：只允许进程内存 TTL 会话（`_ANON_SESSIONS`/`_anon_get`），
    **不触库**；未命中 → 404。
  - 登录用户：按 `user_id` 作用域加载并校验归属（`load_session_for_actor`）；
    归属不符 / 不存在 → 404（统一模糊，不区分，防探测）。
  - 绝不做盲 `load_session` + `save_session` 的跨存储读写。
"""
import os

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core.ratelimit import SlidingWindowLimiter
from app.routers.deps import current_user_optional
from app.services.conversation import build_known_info_view
from app.services.conversation import load_session_for_actor
from app.services.conversation import save_session
from app.services.conversation.corrections import (
    CorrectionError,
    apply_profile_corrections,
)

router = APIRouter(tags=["session"])

# 限流沿用 /api/chat 的「匿名严、登录宽」策略
_anon_limiter = SlidingWindowLimiter(
    int(os.environ.get("RATE_LIMIT_ANON_PER_MIN", "20")), 60)
_user_limiter = SlidingWindowLimiter(
    int(os.environ.get("RATE_LIMIT_USER_PER_MIN", "60")), 60)


@router.get("/api/session/{sid}/known-info")
def get_known_info(sid: str, user=Depends(current_user_optional)):
    """当前会话的「已获知信息清单」（只读）。

    响应 = KnownInfoView：``{empty, ready, turn, groups[], missing[]}``。
    `groups[]` 仅含当前有值的公开画像字段（scalar/list 分组 + 中文 label）；
    `missing[]` 是字段级缺口（primary/destination/hours/companions），
    与 004 引导的字段条件一致。

    ⚠️ 不含 messages / 内部字段 / 策略决策 / 密钥。
    ⚠️ 归属不符与不存在统一返回 404（不区分，防探测）。
    """
    conv = load_session_for_actor(sid, user)
    if conv is None:
        return JSONResponse({"error": "会话不存在"}, status_code=404)
    return build_known_info_view(conv.profile, conv.turn, conv.ready)


@router.post("/api/session/{sid}/corrections")
async def post_corrections(sid: str, request: Request,
                           user=Depends(current_user_optional)):
    """纠正/撤回当前会话画像（确定性、零额外 LLM）。

    请求：``{"session_id": "ses_xxx", "corrections": [CorrectionOp, ...]}``。
    `session_id` 以路径为准（body 内同名字段仅作一致性校验）；
    `user_id` / 匿名态绝不采信客户端传入，由服务端从 cookie 解析。

    响应（200 · CorrectionResult）：``ok/session_id/profile/summary/ready/
    turn/known_info/applied``；不追加聊天消息、不产生 tool_calls、不生成行程。
    错误：400/422 校验失败（整批不写、逐项可读 detail）、429 限流、
    404 归属不符或会话不存在（二者统一，防探测）。
    """
    limiter = _user_limiter if user else _anon_limiter
    limit_key = user["id"] if user else (
        request.client.host if request.client else "unknown")
    if not limiter.allow(limit_key):
        return JSONResponse({"error": "请求太频繁，请稍后再试"}, status_code=429)

    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "detail": "请求体不是合法 JSON"},
                            status_code=400)
    if not isinstance(body, dict):
        return JSONResponse({"ok": False, "detail": "请求体必须是 JSON 对象"},
                            status_code=400)
    body_sid = body.get("session_id")
    if body_sid is not None and body_sid != sid:
        return JSONResponse({"ok": False, "detail": "session_id 与路径不一致"},
                            status_code=400)

    conv = load_session_for_actor(sid, user)
    if conv is None:
        return JSONResponse({"error": "会话不存在"}, status_code=404)

    try:
        result = apply_profile_corrections(conv, body)
    except CorrectionError as e:
        return JSONResponse(
            {"ok": False, "detail": e.detail, "errors": e.errors},
            status_code=e.status_code)

    # 匿名仅内存 TTL；登录按 user_id 落库（绝不盲 load+save）
    save_session(conv, user_id=user["id"] if user else None)
    return result
