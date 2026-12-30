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
from app.routers.deps import current_user_optional, require_user
from app.services import evidence as evidence_svc
from app.services import source_feedback as source_feedback_svc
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

    cross = evidence_svc.build_cross_checks(
        city=city_s, name=name_s, dimension=dim_s, limit=lim
    )
    cross["source_ledger"] = evidence_svc.flatten_source_ledger(cross.get("groups") or [])
    cross["video_links"] = evidence_svc.build_video_links(city=city_s, name=name_s)
    cross["attribution_ledger"] = evidence_svc.build_attribution_ledger()
    return cross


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
    user=Depends(require_user),
):
    """在线来源保存（需登录）：JSON body → web_search.online_import；未登录 401，校验失败 400，成功 200。"""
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


# ---------------------------------------------------------------------------
# 009 US1：信源反馈三端点（contracts K1/K2/K5，data-model §5）
# ---------------------------------------------------------------------------

FEEDBACK_ANON_HEADER = "X-Feedback-Anon-Id"

# 写限流器（匿名严、登录宽）；阈值可从 config/env 调整，GET 不受限流影响
_feedback_anon_limiter = SlidingWindowLimiter(
    int(getattr(config, "SOURCE_FEEDBACK_RATE_ANON_PER_MIN", 20)), 60
)
_feedback_user_limiter = SlidingWindowLimiter(
    int(getattr(config, "SOURCE_FEEDBACK_RATE_USER_PER_MIN", 60)), 60
)


def reset_feedback_limiters():
    """按当前 config 阈值重置反馈写限流器并清空计数（测试/运维用）。"""
    _feedback_anon_limiter.max_events = int(
        getattr(config, "SOURCE_FEEDBACK_RATE_ANON_PER_MIN", 20)
    )
    _feedback_user_limiter.max_events = int(
        getattr(config, "SOURCE_FEEDBACK_RATE_USER_PER_MIN", 60)
    )
    _feedback_anon_limiter._hits.clear()
    _feedback_user_limiter._hits.clear()


def _resolve_feedback_subject(user, anon_header, *, require_valid_anon):
    """解析反馈主体，返回 ``(subject_kind, subject_id)`` 或 ``None``。

    - 登录用户（``Depends(current_user_optional)``）优先，忽略匿名 header；
    - 否则匿名 header 合法（``is_valid_anon_id``）时取 ``("anon", header)``；
    - 都不满足返回 ``None``：写端点（``require_valid_anon=True``）转 400，
      GET（``require_valid_anon=False``）视为空匿名主体直接返回空 items。
    """
    if user:
        return ("user", str(user["id"]))
    if source_feedback_svc.is_valid_anon_id(anon_header):
        return ("anon", anon_header)
    return None


def _enforce_feedback_write_rate_limit(request: Request, subject):
    """写端点限流：登录按 ``user["id"]``、匿名按客户端 IP（与搜索/导入口径一致）；
    超限 429（零写库）。匿名不再按 ``X-Feedback-Anon-Id`` 计数，避免换 header 绕过。
    """
    subject_kind, subject_id = subject
    if subject_kind == "user":
        limiter = _feedback_user_limiter
        key = subject_id
    else:
        limiter = _feedback_anon_limiter
        key = request.client.host if request.client else "unknown"
    if not limiter.allow(key):
        raise HTTPException(status_code=429, detail="请求太频繁，请稍后再试")


def _feedback_defaults():
    """当前生效的权重参数默认值（读 config 当前值）。"""
    return {
        "min_weight": float(getattr(config, "SOURCE_FEEDBACK_MIN_WEIGHT", 0.6)),
        "max_weight": float(getattr(config, "SOURCE_FEEDBACK_MAX_WEIGHT", 1.8)),
        "step": float(getattr(config, "SOURCE_FEEDBACK_STEP", 0.1)),
        "half_life_days": float(
            getattr(config, "SOURCE_FEEDBACK_HALF_LIFE_DAYS", 30)
        ),
    }


async def _read_feedback_json_object(request: Request, *, allow_empty=False):
    """手动解析 JSON 对象 body；非法 JSON 或非 dict 一律 400（带非空 detail）。"""
    raw = await request.body()
    if allow_empty and not raw.strip():
        return {}
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(
            status_code=400, detail="请求体必须为合法 JSON 对象"
        ) from None
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="请求体必须为 JSON 对象")
    return data


@router.get("/api/evidence/feedback")
async def list_source_feedback(
    request: Request,
    source_key: str = "",
    user=Depends(current_user_optional),
):
    """查询当前主体的信源反馈列表（GET 不限流；匿名无合法标识返回空 items 200）。"""
    subject = _resolve_feedback_subject(
        user,
        request.headers.get(FEEDBACK_ANON_HEADER),
        require_valid_anon=False,
    )
    if subject is None:
        return {"ok": True, "items": [], "defaults": _feedback_defaults()}
    subject_kind, subject_id = subject
    items = source_feedback_svc.list_feedback(
        subject_kind,
        subject_id,
        source_key=(source_key or "").strip() or None,
    )
    return {"ok": True, "items": items, "defaults": _feedback_defaults()}


@router.post("/api/evidence/feedback")
async def submit_source_feedback(
    request: Request,
    user=Depends(current_user_optional),
):
    """写入/撤销一条信源反馈：up/down/clear 三态，返回精确三键 {ok,item,cleared}。

    执行顺序冻结：主体解析 → 匿名 header 校验（400）→ 写限流（429）→
    手动解析 JSON（400）→ 服务校验（ValueError → 400）→ 精确键响应。
    body 中的 ``user_id`` 等未知键一律忽略。
    """
    subject = _resolve_feedback_subject(
        user,
        request.headers.get(FEEDBACK_ANON_HEADER),
        require_valid_anon=True,
    )
    if subject is None:
        raise HTTPException(status_code=400, detail="缺少或非法的匿名标识请求头")
    _enforce_feedback_write_rate_limit(request, subject)

    payload = await _read_feedback_json_object(request)

    value = payload.get("value")
    source_key = payload.get("source_key")
    if source_key is not None and not isinstance(source_key, str):
        raise HTTPException(status_code=400, detail="source_key 必须为字符串")
    evidence_id = payload.get("evidence_id")
    if evidence_id is not None and (
        isinstance(evidence_id, bool) or not isinstance(evidence_id, int)
    ):
        raise HTTPException(status_code=400, detail="证据编号必须为整数")
    dimension = payload.get("dimension")
    if dimension is None:
        dimension = "*"
    elif not isinstance(dimension, str):
        raise HTTPException(status_code=400, detail="维度参数非法")
    reason = payload.get("reason")
    if reason is None:
        reason = ""
    elif not isinstance(reason, str):
        raise HTTPException(status_code=400, detail="反馈原因非法")

    subject_kind, subject_id = subject
    try:
        item = source_feedback_svc.submit_feedback(
            subject_kind,
            subject_id,
            value=value,
            source_key=source_key,
            evidence_id=evidence_id,
            dimension=dimension,
            reason=reason,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return {"ok": True, "item": item, "cleared": value == "clear"}


@router.post("/api/evidence/feedback/reset")
async def reset_source_feedback(
    request: Request,
    user=Depends(current_user_optional),
):
    """清除当前主体的信源反馈（返回 {ok,cleared}）。

    - ``source_key`` 键缺失或值为 ``null`` → 清空该主体全部反馈，忽略 ``dimension``；
    - ``source_key`` 为非 ``None`` 值：非字符串或 strip 后为空 → 400；
      合法字符串才按信源过滤（此时按 ``dimension`` 过滤，非法仍 400）。
    """
    subject = _resolve_feedback_subject(
        user,
        request.headers.get(FEEDBACK_ANON_HEADER),
        require_valid_anon=True,
    )
    if subject is None:
        raise HTTPException(status_code=400, detail="缺少或非法的匿名标识请求头")
    _enforce_feedback_write_rate_limit(request, subject)

    payload = await _read_feedback_json_object(request, allow_empty=True)

    source_key = payload.get("source_key")
    if source_key is None:
        # 未提供 source_key：清空该主体全部反馈，dimension 一律忽略
        effective_source_key = None
        effective_dimension = None
    else:
        if not isinstance(source_key, str):
            raise HTTPException(status_code=400, detail="source_key 必须为字符串")
        effective_source_key = source_key.strip()
        if not effective_source_key:
            raise HTTPException(status_code=400, detail="source_key 不能为空")
        effective_dimension = payload.get("dimension")
        if effective_dimension is not None and not isinstance(
            effective_dimension, str
        ):
            raise HTTPException(status_code=400, detail="维度参数非法")

    subject_kind, subject_id = subject
    try:
        count = source_feedback_svc.clear_feedback(
            subject_kind,
            subject_id,
            source_key=effective_source_key,
            dimension=effective_dimension,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return {"ok": True, "cleared": int(count)}


# ---------------------------------------------------------------------------
# 009 US2：优先级预览只读端点（contracts K4/K5，data-model §4.2/§5，T014）
# ---------------------------------------------------------------------------


@router.get("/api/evidence/priorities")
async def list_evidence_priorities(
    request: Request,
    city: str = "",
    name: str = "",
    dimension: str = "",
    limit: str = "50",
    include_prompt: str = "0",
    user=Depends(current_user_optional),
):
    """优先级预览：交叉验证分组 + 当前主体偏好权重排序与喂料代表（GET 只读、不限流）。

    - 参数校验同 007 ``GET /api/evidence``（非法 → 400）；``include_prompt`` 仅 0/1；
    - 匿名 header 缺失/非法按空主体（不 400）；
    - ``include_prompt=1`` 时响应额外含 ``prompt_text``；为 0 时不含该键。
    """
    city_s = (city or "").strip() or None
    name_s = (name or "").strip() or None
    dim_s = (dimension or "").strip() or None

    if dim_s is not None and dim_s not in evidence_svc.DIMENSIONS:
        raise HTTPException(status_code=400, detail=f"不支持的事实维度: {dim_s}")

    lim_str = (limit or "").strip()
    if not re.fullmatch(r"-?\d+", lim_str):
        raise HTTPException(
            status_code=400, detail=f"limit 必须为 1~200 的整数: {limit}"
        )
    try:
        lim = int(lim_str)
    except ValueError:
        raise HTTPException(
            status_code=400, detail=f"limit 必须为 1~200 的整数: {limit}"
        ) from None
    if lim < 1 or lim > 200:
        raise HTTPException(
            status_code=400, detail=f"limit 必须在 1~200 之间: {lim}"
        )

    inc_prompt = (include_prompt or "").strip()
    if inc_prompt not in ("0", "1"):
        raise HTTPException(
            status_code=400, detail=f"include_prompt 仅支持 0/1: {include_prompt}"
        )

    subject = _resolve_feedback_subject(
        user,
        request.headers.get(FEEDBACK_ANON_HEADER),
        require_valid_anon=False,
    )
    if subject is None:
        feedback_rows = []
    else:
        subject_kind, subject_id = subject
        feedback_rows = source_feedback_svc.get_subject_feedback_rows(
            subject_kind, subject_id
        )

    cross = evidence_svc.build_cross_checks(
        city=city_s, name=name_s, dimension=dim_s, limit=lim
    )
    groups = source_feedback_svc.annotate_priority_groups(
        cross.get("groups") or [], feedback_rows
    )

    body = {
        "ok": True,
        "filters": cross.get("filters"),
        "groups": groups,
        "source_ledger": evidence_svc.flatten_source_ledger(groups),
        "video_links": evidence_svc.build_video_links(city=city_s, name=name_s),
        "attribution_ledger": evidence_svc.build_attribution_ledger(),
        "cross_validation_status_unchanged": True,
    }
    if inc_prompt == "1":
        weights_map = {}
        for g in groups:
            for c in g.get("priority_citations") or []:
                weights_map[c.get("evidence_id")] = c.get("preference_weight", 1.0)
        if city_s:
            prompt_text = evidence_svc.build_prompt_evidence_text(
                city_s, limit=lim, weights=weights_map
            )
        else:
            prompt_text = ""
        body["prompt_text"] = prompt_text
    return body
