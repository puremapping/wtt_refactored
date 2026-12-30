#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文旅局智能体开发台路由（仅 agency 身份）"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.routers.deps import require_user
from app.services import agent_testbench
from app.services import agents as agent_svc

router = APIRouter(prefix="/api/agents", tags=["agents"])


def _require_agency(user):
    """取当前用户的团队。非文旅局返回 (None, 错误响应)"""
    if not user:
        return None, JSONResponse({"error": "请先登录"}, status_code=401)
    if user.get("role") != "agency":
        return None, JSONResponse({"error": "仅文旅局账号可管理智能体"}, status_code=403)
    if not user.get("org_id"):
        return None, JSONResponse({"error": "账号未关联机构"}, status_code=400)
    return user["org_id"], None


@router.get("/protocols")
def api_protocols():
    """外部智能体可选的协议与支持矩阵（给 /console 表单的下拉用）

    ⚠️ 不需要认证 —— 只是静态选项与能力清单，不含任何凭据或机构信息。
    协议详情默认折叠或外链；未测通形态显式标注未支持；逐次预览不在契约内。
    """
    from app.services.agent_protocols import (
        CONSENT_FIELDS, DEFAULT_PERSONAL_DATA_OPT_IN, PERSONAL_DATA_WHITELIST,
        PER_TURN_PREVIEW_ENABLED, protocol_capabilities, protocol_choices,
    )
    from app.services.agent_runtime import CONSENT_TTL_SECONDS, TRUST_DECISIONS

    return {
        "items": protocol_choices(),
        "capabilities": protocol_capabilities(),
        "consent": {
            "fields": list(CONSENT_FIELDS),
            "trust_decisions": list(TRUST_DECISIONS),
            "personal_data_opt_in_default": DEFAULT_PERSONAL_DATA_OPT_IN,
            "personal_data_whitelist": list(PERSONAL_DATA_WHITELIST),
            "protocol_disclosure": "collapsed_or_external_link",
            "per_turn_preview_enabled": PER_TURN_PREVIEW_ENABLED,
            "consent_ttl_seconds": CONSENT_TTL_SECONDS,
        },
        "demo_simulation": {
            "modes": list(agent_testbench.DEMO_MODES),
            "simulation_label": agent_testbench.SIMULATION_LABEL,
            "separated_from_real": True,
        },
    }


@router.get("")
def api_list_agents(user=Depends(require_user)):
    team_id, err = _require_agency(user)
    if err:
        return err
    return {"items": agent_svc.list_agents(team_id)}


@router.post("")
async def api_create_agent(request: Request, user=Depends(require_user)):
    team_id, err = _require_agency(user)
    if err:
        return err
    body = await request.json()
    try:
        aid = agent_svc.create_agent(
            team_id, user["id"],
            name=body.get("name", ""),
            region=body.get("region", ""),
            description=body.get("description", ""),
            prompt=body.get("prompt", ""),
            kind=body.get("kind", "builtin"),
            endpoint=body.get("endpoint", ""),
            auth=body.get("auth", ""),
            protocol=body.get("protocol", "generic"))
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    return {"id": aid, "ok": True}


# 手动校验并返回 400，避免 FastAPI 的字段校验错误把鉴权输入回显给客户端。
@router.post("/test", openapi_extra={
    "requestBody": {"required": True, "content": {"application/json": {"schema": {
        "type": "object", "required": ["question"],
        "properties": {
            "agent_id": {"type": "string", "description": "仅编辑时提供"},
            "endpoint": {"type": "string", "format": "uri"},
            "protocol": {"type": "string", "enum": ["generic", "dify", "coze"]},
            "region": {"type": "string"},
            "auth": {"type": "string", "writeOnly": True, "description": "省略复用，空串清除"},
            "question": {"type": "string", "minLength": 1, "maxLength": 2000},
        },
    }}}},
    "responses": {
        "200": {"description": "外站试调结果", "content": {"application/json": {"schema": {
            "type": "object",
            "required": ["ok", "code", "error", "elapsed_ms", "tested_at"],
            "properties": {
                "ok": {"type": "boolean"}, "code": {"type": "string"},
                "error": {"type": "string"}, "elapsed_ms": {"type": "integer"},
                "tested_at": {"type": "string", "format": "date-time"},
            },
        }}}},
        "400": {"description": "配置或测试问题不合法"},
        "401": {"description": "未登录"},
        "403": {"description": "非机构账号"},
        "404": {"description": "智能体不存在或无权限"},
        "429": {"description": "团队测试次数已达上限"},
    },
})
async def api_test_agent(request: Request, user=Depends(require_user)):
    """试调新建或编辑中的外站配置。编辑传 agent_id，省略 auth 复用已保存鉴权。

    演示态可传 demo_state（normal / empty / timeout）：只走三态模拟，
    不写测试结果、不占限流、不发起任何真实外部调用，答复带模拟标识。
    """
    team_id, err = _require_agency(user)
    if err:
        return err
    try:
        body = await request.json()
    except ValueError:
        return JSONResponse({"error": "请提交有效的 JSON"}, status_code=400)
    if isinstance(body, dict) and body.get("demo_state") is not None:
        state = body["demo_state"]
        if state not in agent_testbench.DEMO_MODES:
            return JSONResponse({"error": "未知演示态，仅支持 normal / empty / timeout",
                                 "code": "invalid_demo_state"}, status_code=400)
        answer = agent_testbench.simulate_demo_state(state)
        return {
            "ok": not answer.degraded,
            "code": state if not answer.degraded else state,
            "error": answer.reason,
            "elapsed_ms": 0,
            "tested_at": datetime.now(timezone.utc).isoformat(),
            "is_simulated": True,
            "simulation_label": agent_testbench.SIMULATION_LABEL,
            "source": answer.source,
            "agency_name": answer.agency_name,
        }
    try:
        return await run_in_threadpool(agent_testbench.run_test, team_id, body)
    except agent_testbench.ProbeError as exc:
        return JSONResponse({"error": str(exc), "code": exc.code}, status_code=exc.status)


@router.get("/{agent_id}")
def api_get_agent(agent_id: str, user=Depends(require_user)):
    team_id, err = _require_agency(user)
    if err:
        return err
    a = agent_svc.get_agent(agent_id, team_id)
    if not a:
        return JSONResponse({"error": "不存在或无权限"}, status_code=404)
    return a


@router.post("/{agent_id}")
async def api_update_agent(agent_id: str, request: Request,
                           user=Depends(require_user)):
    team_id, err = _require_agency(user)
    if err:
        return err
    body = await request.json()
    fields = {k: body[k] for k in
              ("name", "region", "description", "prompt", "endpoint", "auth",
               "protocol")
              if k in body}
    try:
        ok = agent_svc.update_agent(agent_id, team_id, **fields)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    return {"ok": ok}


@router.post("/{agent_id}/publish")
def api_publish_agent(agent_id: str, user=Depends(require_user)):
    team_id, err = _require_agency(user)
    if err:
        return err
    r = agent_svc.publish_agent(agent_id, team_id)
    if not r.get("ok"):
        return JSONResponse({"error": r.get("error", "发布失败")}, status_code=400)
    return r


@router.delete("/{agent_id}")
def api_delete_agent(agent_id: str, user=Depends(require_user)):
    team_id, err = _require_agency(user)
    if err:
        return err
    if not agent_svc.delete_agent(agent_id, team_id):
        return JSONResponse({"error": "不存在或无权限"}, status_code=404)
    return {"ok": True}
