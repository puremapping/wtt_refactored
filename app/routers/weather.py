#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""013 US2 · 会话级坐标天气与雨天备选路由（只读查询入口 + 会话坐标/采纳动作）

  - ``GET  /api/weather``：只读，按会话级坐标与出行时段返回 7 天预报、
    weather_context 与雨天备选预览；预报不可用时返回手动晴雨预览，不编造天气。
  - ``GET  /api/weather/coordinates``：只读查看会话级坐标（可清空状态）。
  - ``POST /api/weather/coordinates``：写入/清空会话级坐标（默认仅内存）。
  - ``POST /api/weather/backup/adopt``：仅用户显式采纳后才替换主行程。

路由层只做参数校验、调用服务与组装响应（宪法 I）；``app/main.py`` 装配由
T-U1C 单一负责人收口，本文件不改动 main.py。
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.routers.deps import current_user_optional
from app.services import weather as weather_svc

router = APIRouter(tags=["weather"])


def _clean_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


@router.get("/api/weather")
async def get_weather(
    request: Request,
    session_id: str = "",
    date: str = "",
    city: str = "",
    city_hint: str = "",
    source: str = "manual_input",
    lat: str = "",
    lon: str = "",
    manual_condition: str = "",
    force_refresh: str = "0",
    user=Depends(current_user_optional),
):
    """只读天气查询；成功与预报降级均返回完整 weather_context。"""
    sid = _clean_str(session_id)
    target_date = _clean_str(date)
    coords = None
    if (lat.strip() or lon.strip()) and not (lat.strip() and lon.strip()):
        raise HTTPException(status_code=400, detail="lat 与 lon 必须同时提供")
    if lat.strip() and lon.strip():
        try:
            coords = weather_svc.validate_coordinates({"lon": float(lon), "lat": float(lat)})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

    cond = _clean_str(manual_condition)
    if cond is not None and cond not in weather_svc.MANUAL_CONDITIONS:
        raise HTTPException(
            status_code=400,
            detail=f"manual_condition 仅支持 {weather_svc.MANUAL_CONDITIONS}: {cond}",
        )
    refresh_raw = (force_refresh or "").strip().lower()
    if refresh_raw not in ("", "0", "1", "true", "false"):
        raise HTTPException(status_code=400, detail="force_refresh 仅支持 0/1/true/false")
    force = refresh_raw in ("1", "true")

    try:
        ctx = weather_svc.build_weather_context(
            session_id=sid or "",
            date=target_date,
            coordinates=coords,
            source=source,
            city_hint=_clean_str(city_hint),
            city=_clean_str(city),
            manual_condition=cond,
            force_refresh=force,
            user_id=user["id"] if user else None,
        )
    except weather_svc.SessionLocationAccessDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None

    if ctx.get("rate_limited"):
        return JSONResponse(status_code=429, content=ctx)
    return ctx


@router.get("/api/weather/coordinates")
async def read_session_coordinates(
    session_id: str = "",
    user=Depends(current_user_optional),
):
    """只读读取会话级坐标；未设置或已清空返回 coordinates=None。"""
    sid = _clean_str(session_id)
    if not sid:
        raise HTTPException(status_code=400, detail="session_id 不能为空")
    try:
        loc = weather_svc.get_session_coordinates(
            sid, user_id=user["id"] if user else None
        )
    except weather_svc.SessionLocationAccessDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return loc or {
        "session_id": sid, "coordinates": None, "source": "manual_input",
        "city_hint": None, "cleared": True,
    }


class SessionCoordinatesBody(BaseModel):
    session_id: str
    coordinates: Optional[dict[str, Any]] = None
    source: str = "manual_input"
    city_hint: Optional[str] = None


@router.post("/api/weather/coordinates")
async def write_session_coordinates(
    body: SessionCoordinatesBody,
    user=Depends(current_user_optional),
):
    """写入或清空会话级坐标；默认仅内存，不静默长期保存。"""
    try:
        return weather_svc.set_session_coordinates(
            session_id=body.session_id,
            coordinates=body.coordinates,
            source=body.source,
            city_hint=body.city_hint,
            user_id=user["id"] if user else None,
        )
    except weather_svc.SessionLocationAccessDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


class AdoptBackupBody(BaseModel):
    itinerary: dict[str, Any] = {}
    backup: dict[str, Any] = {}
    weather_backup_adopted: Any = False
    indoor_alternatives: Optional[dict[str, str]] = None


@router.post("/api/weather/backup/adopt")
async def adopt_weather_backup(body: AdoptBackupBody):
    """只有用户显式采纳（weather_backup_adopted=True）才替换主行程。"""
    backup = body.backup
    if body.indoor_alternatives:
        backup = {
            **backup,
            "preview_stops": weather_svc.preview_weather_backup(
                body.itinerary,
                backup.get("condition"),
                indoor_alternatives=body.indoor_alternatives,
            )["preview_stops"],
        }
    return weather_svc.adopt_weather_backup(
        body.itinerary, backup, weather_backup_adopted=body.weather_backup_adopted
    )
