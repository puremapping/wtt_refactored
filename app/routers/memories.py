#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""长期记忆路由（010 US1：候选提取、候选列表/处理、记忆列表；013 US3：单一画像文档、局部编辑留痕与强意图查询经既有入口 additive 暴露）。"""
from fastapi import APIRouter, Depends, HTTPException, Request

import app.core.config as config
from app.core.ratelimit import SlidingWindowLimiter
from app.routers.deps import require_user
from app.services import long_term_memory as svc

router = APIRouter(prefix="/api/memories", tags=["memories"])

_memory_limiter = SlidingWindowLimiter(
    int(getattr(config, "MEMORY_RATE_USER_PER_MIN", 60)), 60
)
# 开关写端点独立限流：同样受 MEMORY_RATE_USER_PER_MIN 约束，但不占用其他记忆业务配额。
_auto_extract_setting_limiter = SlidingWindowLimiter(
    int(getattr(config, "MEMORY_RATE_USER_PER_MIN", 60)), 60
)


def reset_memory_limiter():
    """按当前 config 阈值重置限流器并清空计数。"""
    for lim in (_memory_limiter, _auto_extract_setting_limiter):
        lim.max_events = int(getattr(config, "MEMORY_RATE_USER_PER_MIN", 60))
        lim._hits.clear()


def _check_write_limit(user: dict) -> None:
    key = str(user["id"])
    if not _memory_limiter.allow(key):
        raise HTTPException(status_code=429, detail="请求太频繁，请稍后再试")


def _check_auto_extract_setting_limit(user: dict) -> None:
    key = str(user["id"])
    if not _auto_extract_setting_limiter.allow(key):
        raise HTTPException(status_code=429, detail="请求太频繁，请稍后再试")


async def _read_json_object(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="请求体不是合法 JSON") from None
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="请求体必须是 JSON 对象")
    return body


@router.get("/auto-extract")
async def get_auto_extract(user: dict = Depends(require_user)):
    """读取当前用户对话后自动提取候选的有效开关状态。"""
    return {"ok": True, "enabled": bool(svc.auto_extract_enabled(str(user["id"])))}


@router.post("/auto-extract")
async def set_auto_extract(request: Request, user: dict = Depends(require_user)):
    """设置当前用户对话后自动提取候选的开关（只生成 pending 候选，不自动确认）。"""
    _check_auto_extract_setting_limit(user)
    body = await _read_json_object(request)
    enabled = body.get("enabled")
    if not isinstance(enabled, bool):
        raise HTTPException(status_code=400, detail="enabled 必须是布尔值")
    auto_write = body.get("auto_write_enabled")
    if "auto_write_enabled" in body and not isinstance(auto_write, bool):
        raise HTTPException(status_code=400, detail="auto_write_enabled 必须是布尔值")
    svc.set_auto_extract_enabled(str(user["id"]), enabled)
    result = {"ok": True, "enabled": bool(svc.auto_extract_enabled(str(user["id"])))}
    if "auto_write_enabled" in body:
        uid = str(user["id"])
        result["auto_write_enabled"] = svc.set_auto_write_enabled(uid, auto_write)
        # 旧布尔字段仍表示有效状态；用户保存值与平台总闸另行明确返回。
        result["auto_write_state"] = svc.auto_write_state(uid)
    return result


@router.get("")
async def list_memories(request: Request, user: dict = Depends(require_user)):
    uid = str(user["id"])
    items = svc.list_memories(uid)
    result = {"ok": True, "items": items}
    if request.query_params.get("view") == "013":
        result.update({
            "profile_doc": svc.profile_doc(uid),
            "edit_log": svc.edit_log(uid),
            "strong_intent_constraints": svc.strong_intent_constraints(uid),
            "auto_write_enabled": svc.auto_write_enabled(uid),
            "auto_write_state": svc.auto_write_state(uid),
        })
    return result


@router.get("/candidates")
async def list_candidates(session_id: str = "", user: dict = Depends(require_user)):
    if len(session_id) > svc.MAX_SESSION_ID_LEN:
        raise HTTPException(status_code=400, detail="session_id 过长")
    items = svc.list_candidates(
        str(user["id"]), session_id=session_id.strip() or None
    )
    return {"ok": True, "items": items}


@router.post("/candidates")
async def refresh_candidates(request: Request, user: dict = Depends(require_user)):
    _check_write_limit(user)
    body = await _read_json_object(request)
    session_id = body.get("session_id")
    if (
        not isinstance(session_id, str)
        or not session_id.strip()
        or len(session_id) > svc.MAX_SESSION_ID_LEN
    ):
        raise HTTPException(status_code=400, detail="session_id 不合法")
    uid = str(user["id"])
    sid = session_id.strip()
    try:
        items = svc.refresh_candidates({"id": uid}, sid)
        items = svc.filter_candidates_by_strong_intents(uid, items)
    except svc.NotFoundError:
        raise HTTPException(status_code=404, detail="会话不存在") from None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    resp = {"ok": True, "items": items}
    if body.get("include_profile_doc") is True or body.get("view") == "013":
        resp.update({
            "profile_doc": svc.profile_doc(uid),
            "edit_log": svc.edit_log(uid),
            "strong_intent_constraints": svc.strong_intent_constraints(uid),
            "auto_write_enabled": bool(svc.auto_write_enabled(uid)),
            "auto_write_state": svc.auto_write_state(uid),
        })
    return resp


@router.post("/candidates/{cid}")
async def act_on_candidate(
    cid: str, request: Request, user: dict = Depends(require_user)
):
    _check_write_limit(user)
    body = await _read_json_object(request)
    action = body.get("action")
    if not isinstance(action, str):
        raise HTTPException(status_code=400, detail="action 不合法")
    try:
        if "value" in body:
            r = svc.act_on_candidate(
                str(user["id"]), cid, action, value=body["value"]
            )
        else:
            r = svc.act_on_candidate(str(user["id"]), cid, action)
    except svc.NotFoundError:
        raise HTTPException(status_code=404, detail="记录不存在") from None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return {"ok": True, "candidate": r["candidate"], "memory": r["memory"]}


@router.put("/{mid}")
async def update_memory(
    mid: str, request: Request, user: dict = Depends(require_user)
):
    _check_write_limit(user)
    body = await _read_json_object(request)
    if "value" not in body:
        raise HTTPException(status_code=400, detail="缺少 value 字段")
    uid = str(user["id"])
    # 复用既有动态路径提供画像局部编辑，不增加 OpenAPI 路径；普通记忆编辑由服务原子留痕。
    if mid == "edit-log":
        raise HTTPException(status_code=400, detail="编辑记录仅支持读取或清空")
    if mid == "profile-doc":
        if "before" not in body:
            raise HTTPException(status_code=400, detail="画像局部编辑必须提供 before 字段")
        try:
            return {"ok": True, **svc.record_user_edit(
                uid, body.get("section"), body["before"], body["value"]
            ), "auto_write_state": svc.auto_write_state(uid)}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from None
    try:
        m = svc.update_memory(uid, mid, body["value"])
    except svc.NotFoundError:
        raise HTTPException(status_code=404, detail="记录不存在") from None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    resp = {"ok": True, "memory": m}
    if body.get("include_profile_doc") is True:
        resp.update({
            "profile_doc": svc.profile_doc(uid),
            "edit_log": svc.edit_log(uid),
            "strong_intent_constraints": svc.strong_intent_constraints(uid),
        })
    return resp


@router.delete("/{mid}")
async def delete_memory(mid: str, user: dict = Depends(require_user)):
    _check_write_limit(user)
    if mid == "edit-log":
        return {"ok": True, "cleared": svc.clear_edit_log(str(user["id"]))}
    if mid == "profile-doc":
        raise HTTPException(status_code=400, detail="画像文档不支持逐项记忆删除；请按小标题局部编辑")
    ok_del = svc.delete_memory(str(user["id"]), mid)
    if not ok_del:
        raise HTTPException(status_code=404, detail="记录不存在")
    return {"ok": True, "deleted": 1}


@router.delete("")
async def clear_memories(user: dict = Depends(require_user)):
    _check_write_limit(user)
    n = svc.clear_memories(str(user["id"]))
    return {"ok": True, "cleared": int(n)}
