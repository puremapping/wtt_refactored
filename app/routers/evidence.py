#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨来源事实交叉核对只读路由（007 US2 · contracts K4/K5）

  - `GET /api/evidence`：只读查询 `build_cross_checks`，匿名可读、不写库、不调 LLM。
  - 参数以 `str` 接收并自行校验，保证非法参数返回 HTTP 400（带 `detail`）而非 422。
"""
import re

from fastapi import APIRouter, HTTPException

from app.services import evidence as evidence_svc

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
