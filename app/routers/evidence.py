#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨来源事实交叉核对只读路由（007 US2 · contracts K4/K5）

  - `GET /api/evidence`：只读查询 `build_cross_checks`，匿名可读、不写库、不调 LLM。
  - 参数以 `str` 接收并自行校验，保证非法参数返回 HTTP 400（带 `detail`）而非 422。
"""
import re

from fastapi import APIRouter, Depends, HTTPException, Request

import app.core.config as config
from app.core.ratelimit import SlidingWindowLimiter
from app.routers.deps import current_user_optional
from app.services import evidence as evidence_svc
from app.services import web_search as web_search_svc

router = APIRouter(tags=["evidence"])


@router.get("/api/evidence")
async def list_evidence(city: str = "", name: str = "",
                       dimension: str = "", limit: str = "50"):
    """按城市/名称/维度查询交叉核对分组，limit 仅截取返回组数。"""
    city_s = city.strip() or None
    name_s = name.strip() or None
    dim_s = dimension.strip() or None

    if dim_s is not None and dim_s not in evidence_svc.DIMENSIONS:
        raise HTTPException(status_code=400,
                            detail=f"不支持的事实维度: {dim_s}")

    lim_str = limit.strip()
    if not re.fullmatch(r"-?\d+", lim_str):
        raise HTTPException(
            status_code=400,
            detail=f"limit 必须为 1~200 的整数: {limit}",
        )
    try:
        lim = int(lim_str)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"limit 必须为 1~200 的整数: {limit}",
        ) from None
    if lim < 1 or lim > 200:
        raise HTTPException(
            status_code=400,
            detail=f"limit 必须在 1~200 之间: {lim}",
        )

    return evidence_svc.build_cross_checks(
        city=city_s, name=name_s, dimension=dim_s, limit=lim
    )


# ---------------------------------------------------------------------------
# 008 US2：在线搜索与在线保存（contracts K4/K5，data-model §7.1/§7.2）
# ---------------------------------------------------------------------------

# 限流器（匿名严、登录宽）；阈值可从 config/env 调整
_web_search_anon_limiter = SlidingWindowLimiter(
    int(getattr(config, "WEB_SEARCH_RATE_ANON_PER_MIN", 10)), 60
)
_web_search_user_limiter = SlidingWindowLimiter(
    int(getattr(config, "WEB_SEARCH_RATE_USER_PER_MIN", 30)), 60
)


def reset_web_search_limiters():
    """按当前 config 阈值重置两档限流器并清空计数（测试/运维用）。"""
    _web_search_anon_limiter.max_events = int(
        getattr(config, "WEB_SEARCH_RATE_ANON_PER_MIN", 10)
    )
    _web_search_user_limiter.max_events = int(
        getattr(config, "WEB_SEARCH_RATE_USER_PER_MIN", 30)
    )
    _web_search_anon_limiter._hits.clear()
    _web_search_user_limiter._hits.clear()


def _enforce_web_search_rate_limit(request: Request, user):
    """按登录态选档限流；超限 429（detail 为可读中文）。"""
    limiter = _web_search_user_limiter if user else _web_search_anon_limiter
    key = (
        user["id"]
        if user
        else (request.client.host if request.client else "unknown")
    )
    if not limiter.allow(key):
        raise HTTPException(status_code=429, detail="请求太频繁，请稍后再试")


@router.get("/api/evidence/search")
async def search_evidence(
    request: Request,
    q: str = "",
    max_results: str = "",
    refresh: str = "0",
    user=Depends(current_user_optional),
):
    """联网搜索（带 TTL 缓存）；成功与降级均 200，参数非法 400，超限 429。"""
    _enforce_web_search_rate_limit(request, user)

    query = (q or "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="q 不能为空")
    if len(query) > web_search_svc.MAX_QUERY_LEN:
        raise HTTPException(
            status_code=400,
            detail=f"q 长度不能超过 {web_search_svc.MAX_QUERY_LEN} 字",
        )

    mr_str = (max_results or "").strip()
    effective_max = None
    if mr_str != "":
        if not re.fullmatch(r"\d+", mr_str):
            raise HTTPException(
                status_code=400,
                detail=f"max_results 必须为 1~10 的整数: {max_results}",
            )
        effective_max = int(mr_str)
        if effective_max < 1 or effective_max > web_search_svc.MAX_RESULTS_CAP:
            raise HTTPException(
                status_code=400,
                detail=f"max_results 必须在 1~10 之间: {effective_max}",
            )

    refresh_norm = (refresh or "").strip().lower()
    if refresh_norm not in ("", "0", "1", "true", "false"):
        raise HTTPException(
            status_code=400,
            detail=f"refresh 仅支持 0/1/true/false: {refresh}",
        )
    force_refresh = refresh_norm in ("1", "true")

    try:
        return web_search_svc.search_with_cache(
            query, max_results=effective_max, force_refresh=force_refresh
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


def _invalid_body_detail(message):
    return [
        {
            "index": None,
            "field": None,
            "code": "invalid_body",
            "message": message,
        }
    ]


@router.post("/api/evidence/online-import")
async def import_online_evidence(
    request: Request,
    user=Depends(current_user_optional),
):
    """在线来源保存：JSON body → web_search.online_import；校验失败 400，成功 200。"""
    _enforce_web_search_rate_limit(request, user)

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(
            status_code=400,
            detail=_invalid_body_detail("请求体必须为合法 JSON 对象"),
        ) from None
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400,
            detail=_invalid_body_detail("请求体必须为 JSON 对象"),
        )

    city = payload.get("city")
    if city is None:
        city = ""
    name = payload.get("name")
    if name is None:
        name = ""
    citations = payload.get("citations")
    if citations is None:
        citations = []

    result = web_search_svc.online_import(city, name, citations)
    if not result.get("ok"):
        errors = result.get("errors") or _invalid_body_detail("导入校验失败")
        raise HTTPException(status_code=400, detail=errors)
    return result
