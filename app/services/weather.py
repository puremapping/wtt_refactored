#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""013 US2 · 会话级坐标天气与雨天备选服务（离线可测、不编造天气）

契约来源：
  - ``data-model.md`` §1「行程表.weather_backup」、§2「用户所在地.session_id /
    coordinates / source / city_hint」
  - ``contracts/integration-contracts.md`` §1.3「weather_context /
    weather_backup_adopted」、§3「天气查询」

不变量：
  1. 坐标仅会话级有效，可清空，默认不静默写库；拒绝定位不阻断任何功能。
  2. 按坐标与出行时段查询 7 天预报，显式超时 + 响应体上限 + 限流 + TTL 缓存。
  3. 预报不可用时返回手动晴雨预览入口，不编造温度、降水概率或天气现象。
  4. 雨天备选只生成预览；只有用户显式采纳（weather_backup_adopted=True）才
     替换主行程，不采纳则主行程原样不变。
  5. 默认零外联：WEATHER_ALLOW_EXTERNAL 为 False 且未注入假传输时不构造真实
     httpx 客户端；离线测试用 FakeWeatherTransport / httpx.MockTransport。
"""
from __future__ import annotations

import copy
import json
import math
import threading
import time
from datetime import date as date_type
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx

import app.core.config as config
from app.core import db
from app.core.ratelimit import SlidingWindowLimiter

# 记录原始 Client 以辨别离线测试注入（fixtures_013.install_fake_weather_client）
_DEFAULT_HTTPX_CLIENT = httpx.Client

SOURCES = ("manual_input", "optional_location_grant")
MANUAL_CONDITIONS = ("sunny", "rainy")
FALLBACK_NOTICE = "未获取实时天气预报，请手动选择晴/雨以预览行程；不提供未经验证的天气数据。"
CACHE_MAX_ENTRIES = 256

# 无坐标且无城市代表点时的兜底表（与会话级 city_hint 对齐，非用户精确定位）
CITY_REPRESENTATIVE_POINTS: dict[str, tuple[float, float]] = {
    "北京": (116.397, 39.918),
    "成都": (104.066, 30.657),
    "上海": (121.473, 31.230),
    "西安": (108.940, 34.342),
    "广州": (113.264, 23.129),
    "深圳": (114.058, 22.543),
    "杭州": (120.155, 30.274),
    "南京": (118.797, 32.060),
    "武汉": (114.305, 30.593),
    "重庆": (106.551, 29.563),
}


class WeatherUnavailable(Exception):
    """预报查询不可用（超时 / 超限 / 畸形 / 未启用 / 限流等）。"""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason
        self.message = message


# ---------------------------------------------------------------------------
# 会话级用户所在地（data-model.md §2）
# ---------------------------------------------------------------------------

_LOCK = threading.Lock()
_SESSION_LOCATIONS: dict[tuple[Optional[str], str], dict[str, Any]] = {}
_CACHE: dict[tuple, dict[str, Any]] = {}
_WEATHER_LIMITER = SlidingWindowLimiter(
    max(1, int(getattr(config, "WEATHER_RATE_PER_MIN", 12))), 60
)


def reset_weather_state():
    """清空会话级坐标、预报缓存与限流计数（测试/运维用）。"""
    with _LOCK:
        _SESSION_LOCATIONS.clear()
        _CACHE.clear()
    _WEATHER_LIMITER._hits.clear()
    _WEATHER_LIMITER.max_events = max(1, int(getattr(config, "WEATHER_RATE_PER_MIN", 12)))


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _today_cn() -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=8)).date().isoformat()


def validate_coordinates(value: Any) -> dict[str, float]:
    """校验经纬度并统一为 ``{"lon": ..., "lat": ...}``；非法坐标抛 ValueError。"""
    if isinstance(value, dict):
        lon = value.get("lon", value.get("longitude"))
        lat = value.get("lat", value.get("latitude"))
    elif isinstance(value, (list, tuple)) and len(value) == 2:
        lon, lat = value
    else:
        raise ValueError("坐标必须为含 lon/lat 的对象或二元组")
    try:
        lon_f, lat_f = float(lon), float(lat)
    except (TypeError, ValueError) as exc:
        raise ValueError("坐标必须为数值") from exc
    if not (math.isfinite(lon_f) and math.isfinite(lat_f)):
        raise ValueError("坐标必须为有限数值")
    if not (-180.0 <= lon_f <= 180.0 and -90.0 <= lat_f <= 90.0):
        raise ValueError("坐标超出经纬度合法范围")
    return {"lon": round(lon_f, 6), "lat": round(lat_f, 6)}


def _validate_source(source: Any) -> str:
    src = str(source or "manual_input").strip()
    if src not in SOURCES:
        raise ValueError(f"所在地来源仅支持 {SOURCES}: {source}")
    if src == "optional_location_grant" and not getattr(
        config, "SESSION_COORDINATES_ALLOW_LOCATION_GRANT", False
    ):
        raise ValueError("未开启可选授权定位；拒绝定位不阻断任何功能，可改用手动输入")
    return src


def _validate_session_id(session_id: Any) -> str:
    sid = str(session_id or "").strip()
    if not sid:
        raise ValueError("session_id 不能为空")
    return sid


def _validate_city_hint(city_hint: Any) -> Optional[str]:
    if city_hint is None:
        return None
    text = str(city_hint).strip()
    return text or None


class SessionLocationAccessDenied(PermissionError):
    """不存在与无归属统一拒绝，不提供会话探测信息。"""


def require_session_location_access(session_id: str, user_id: Optional[str] = None) -> str:
    """登录查真实会话归属；匿名仅沿用内存会话规则，sid 不是强身份。"""
    sid = _validate_session_id(session_id)
    allowed = False
    if user_id:
        if db.DB_PATH.exists():
            with db.connect() as conn:
                allowed = conn.execute(
                    "SELECT 1 FROM sessions WHERE id=? AND user_id=?",
                    (sid, user_id),
                ).fetchone() is not None
    else:
        from app.services.conversation.store import load_session_for_actor
        allowed = load_session_for_actor(sid) is not None
    if not allowed:
        raise SessionLocationAccessDenied("无法访问会话坐标")
    return sid


def set_session_coordinates(
    session_id: str,
    coordinates: Optional[dict[str, float]] = None,
    source: str = "manual_input",
    city_hint: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict[str, Any]:
    """写入或清空会话级坐标；默认仅内存，不静默长期保存。

    ``coordinates=None`` 且 ``city_hint=None`` 表示清空，会话结束即失效。
    """
    sid = require_session_location_access(session_id, user_id)
    src = _validate_source(source)
    hint = _validate_city_hint(city_hint)
    coords = validate_coordinates(coordinates) if coordinates is not None else None

    cleared = coords is None and hint is None
    record = {
        "session_id": sid,
        "coordinates": coords,
        "source": src,
        "city_hint": hint,
        "cleared": cleared,
        "updated_at": _now_iso(),
    }

    with _LOCK:
        if cleared:
            _SESSION_LOCATIONS.pop((user_id, sid), None)
        else:
            _SESSION_LOCATIONS[(user_id, sid)] = {**record, "_ts": time.time()}

    if getattr(config, "SESSION_COORDINATES_PERSIST", False) and user_id:
        _persist_session_location(sid, user_id, coords, src, hint, cleared)
    return record


def get_session_coordinates(session_id: str, user_id: Optional[str] = None) -> Optional[dict]:
    """读取会话级坐标（TTL 过期即清除）；未设置返回 None。"""
    sid = require_session_location_access(session_id, user_id)
    with _LOCK:
        rec = _SESSION_LOCATIONS.get((user_id, sid))
        if rec is None:
            rec = _load_session_location(sid, user_id) if (
                getattr(config, "SESSION_COORDINATES_PERSIST", False) and user_id
            ) else None
            if rec is not None:
                _SESSION_LOCATIONS[(user_id, sid)] = rec
        if rec is not None:
            ttl = max(60, int(getattr(config, "SESSION_COORDINATES_TTL_SECONDS", 21600)))
            if time.time() - float(rec.get("_ts", time.time())) > ttl:
                _SESSION_LOCATIONS.pop((user_id, sid), None)
                rec = None
    if rec is None:
        return None
    return {
        "session_id": sid,
        "coordinates": copy.deepcopy(rec.get("coordinates")),
        "source": rec.get("source", "manual_input"),
        "city_hint": rec.get("city_hint"),
        "updated_at": rec.get("updated_at"),
    }


def clear_session_coordinates(session_id: str, user_id: Optional[str] = None) -> dict[str, Any]:
    """随时清空会话级坐标；拒绝定位亦不阻断功能。"""
    sid = require_session_location_access(session_id, user_id)
    with _LOCK:
        _SESSION_LOCATIONS.pop((user_id, sid), None)
    if getattr(config, "SESSION_COORDINATES_PERSIST", False) and user_id:
        _persist_session_location(sid, user_id, None, "manual_input", None, True)
    return {
        "session_id": sid,
        "coordinates": None,
        "source": "manual_input",
        "city_hint": None,
        "cleared": True,
    }


def _persist_session_location(sid, user_id, coords, src, hint, cleared) -> None:
    """仅在显式开启 SESSION_COORDINATES_PERSIST 且登录用户时写 session_locations。"""
    if not db.DB_PATH.exists():
        return
    try:
        with db.connect() as conn:
            if cleared:
                conn.execute("DELETE FROM session_locations WHERE session_id=? AND user_id=?", (sid, user_id))
            else:
                conn.execute(
                    "INSERT OR REPLACE INTO session_locations "
                    "(session_id, user_id, coordinates, source, city_hint, created_at, updated_at) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (
                        sid, user_id,
                        json.dumps(coords, ensure_ascii=False) if coords else None,
                        src, hint, _now_iso(), _now_iso(),
                    ),
                )
    except Exception:
        # 会话级信息写库失败不影响主流程（匿名与默认配置下永不触达）
        pass


def _load_session_location(sid, user_id) -> Optional[dict]:
    if not db.DB_PATH.exists():
        return None
    try:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT session_id, coordinates, source, city_hint, updated_at "
                "FROM session_locations WHERE session_id=? AND user_id=?",
                (sid, user_id),
            ).fetchone()
    except Exception:
        return None
    if row is None:
        return None
    try:
        coords = json.loads(row["coordinates"]) if row["coordinates"] else None
    except (TypeError, ValueError):
        coords = None
    try:
        updated = datetime.fromisoformat(row["updated_at"])
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        timestamp = updated.timestamp()
    except (TypeError, ValueError):
        return None
    ttl = max(60, int(getattr(config, "SESSION_COORDINATES_TTL_SECONDS", 21600)))
    if time.time() - timestamp > ttl:
        return None
    return {
        "session_id": row["session_id"],
        "coordinates": validate_coordinates(coords) if coords else None,
        "source": row["source"] or "manual_input",
        "city_hint": row["city_hint"],
        "updated_at": row["updated_at"],
        "_ts": timestamp,
    }


def _representative_point(city: Optional[str]) -> Optional[dict[str, float]]:
    """城市代表点兜底；仅用于无坐标时，不冒充用户所在地。"""
    if not city:
        return None
    point = CITY_REPRESENTATIVE_POINTS.get(str(city).strip())
    if point is not None:
        return {"lon": point[0], "lat": point[1]}
    if not db.DB_PATH.exists():
        return None
    try:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT AVG(lon) AS lon, AVG(lat) AS lat FROM attractions "
                "WHERE city=? AND lon IS NOT NULL AND lat IS NOT NULL",
                (str(city).strip(),),
            ).fetchone()
        if row and row["lon"] is not None and row["lat"] is not None:
            return validate_coordinates({"lon": row["lon"], "lat": row["lat"]})
    except Exception:
        pass
    return None


def resolve_location(
    session_id: str = "",
    coordinates: Optional[dict[str, float]] = None,
    source: str = "manual_input",
    city_hint: Optional[str] = None,
    city: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict[str, Any]:
    """按「当下显式坐标 > 会话级坐标 > city_hint 代表点 > city 代表点」解析。

    仅会话坐标标记为 user location；代表点显式标注 ``basis``，不写成用户坐标。
    """
    src = _validate_source(source)
    hint = _validate_city_hint(city_hint)
    sid = str(session_id or "").strip()
    session_rec = get_session_coordinates(sid, user_id) if sid else None

    if coordinates is not None:
        return {
            "coordinates": validate_coordinates(coordinates),
            "location_source": src,
            "city_hint": hint,
            "basis": "explicit_coordinates",
            "session_id": sid or None,
        }
    if session_rec and session_rec.get("coordinates"):
        return {
            "coordinates": session_rec["coordinates"],
            "location_source": session_rec.get("source", "manual_input"),
            "city_hint": session_rec.get("city_hint") or hint,
            "basis": "session_coordinates",
            "session_id": sid,
        }
    effective_hint = hint or (session_rec.get("city_hint") if session_rec else None)
    for candidate in (effective_hint, city):
        point = _representative_point(candidate)
        if point is not None:
            return {
                "coordinates": point,
                "location_source": "city_representative_point",
                "city_hint": effective_hint,
                "city": candidate,
                "basis": "city_representative_point",
                "session_id": sid or None,
            }
    return {
        "coordinates": None,
        "location_source": None,
        "city_hint": effective_hint,
        "basis": "none",
        "session_id": sid or None,
    }


# ---------------------------------------------------------------------------
# 7 天预报查询（超时 / 响应体上限 / 限流）
# ---------------------------------------------------------------------------

_WEATHER_CODES = {
    0: "晴", 1: "大部晴朗", 2: "多云", 3: "阴",
    45: "雾", 48: "冻雾",
    51: "毛毛雨", 53: "毛毛雨", 55: "强毛毛雨",
    56: "冻毛毛雨", 57: "强冻毛毛雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "冻雨", 67: "强冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "雪粒",
    80: "阵雨", 81: "强阵雨", 82: "暴雨阵雨",
    85: "阵雪", 86: "强阵雪",
    95: "雷暴", 96: "雷暴伴冰雹", 99: "强雷暴伴冰雹",
}


def weather_label(code: Optional[int]) -> str:
    if code is None:
        return "未知"
    return _WEATHER_CODES.get(int(code), "未知天气代码")


def _is_rainy(code: Optional[int], precipitation_probability: Optional[float]) -> bool:
    if code is not None and int(code) >= 51:
        return True
    return precipitation_probability is not None and precipitation_probability >= 50


def _check_external_gate() -> None:
    if not getattr(config, "WEATHER_ENABLED", True):
        raise WeatherUnavailable("disabled", "天气查询已关闭")
    # 离线测试注入的假传输（httpx.Client 被替换为 MockTransport 客户端）允许查询
    if httpx.Client is not _DEFAULT_HTTPX_CLIENT:
        return
    if not getattr(config, "WEATHER_ALLOW_EXTERNAL", False):
        raise WeatherUnavailable(
            "external_disabled", "外部天气查询未启用（WEATHER_ALLOW_EXTERNAL=false）"
        )


# 离线注入假传输且未开启外联时使用保留测试域，杜绝真实外部服务请求
_OFFLINE_FORECAST_URL = "https://example.invalid/013/forecast"


def _resolve_base_url() -> str:
    url = str(getattr(config, "WEATHER_BASE_URL", "")).strip()
    if (
        not getattr(config, "WEATHER_ALLOW_EXTERNAL", False)
        and httpx.Client is not _DEFAULT_HTTPX_CLIENT
    ):
        return _OFFLINE_FORECAST_URL
    return url


def _bounded_json(response: httpx.Response, max_bytes: int) -> dict:
    chunks: list[bytes] = []
    total = 0
    for chunk in response.iter_bytes():
        total += len(chunk)
        if total > max_bytes:
            raise WeatherUnavailable("oversized", "天气响应体超过上限")
        chunks.append(chunk)
    raw = b"".join(chunks)
    if not raw.strip():
        raise WeatherUnavailable("empty", "天气服务返回空响应")
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise WeatherUnavailable("malformed", "天气响应不是合法 JSON") from exc
    if not isinstance(parsed, dict):
        raise WeatherUnavailable("malformed", "天气响应结构无效")
    return parsed


def _normalize_daily(payload: dict) -> list[dict[str, Any]]:
    daily = payload.get("daily")
    if not isinstance(daily, dict):
        raise WeatherUnavailable("malformed", "天气响应缺少 daily 字段")
    times = daily.get("time")
    codes = daily.get("weather_code")
    highs = daily.get("temperature_2m_max")
    lows = daily.get("temperature_2m_min")
    probs = daily.get("precipitation_probability_max")
    if not all(isinstance(x, list) for x in (times, codes, highs, lows)):
        raise WeatherUnavailable("malformed", "天气响应 daily 字段格式无效")
    n = len(times)
    wanted = max(1, min(7, int(getattr(config, "WEATHER_FORECAST_DAYS", 7))))
    if n < wanted or any(len(x) != n for x in (codes, highs, lows)):
        raise WeatherUnavailable("malformed", "7 天预报数组长度不一致或不足")
    if probs is not None and len(probs) != n:
        raise WeatherUnavailable("malformed", "降水概率数组长度不一致")

    days: list[dict[str, Any]] = []
    for i in range(wanted):
        try:
            day_str = date_type.fromisoformat(str(times[i])).isoformat()
            code = int(codes[i])
            high = float(highs[i])
            low = float(lows[i])
            prob = float(probs[i]) if probs is not None and probs[i] is not None else None
        except (TypeError, ValueError) as exc:
            raise WeatherUnavailable("malformed", "天气响应存在非法日期或数值") from exc
        days.append({
            "date": day_str,
            "weather_code": code,
            "label": weather_label(code),
            "high": round(high, 1),
            "low": round(low, 1),
            "precipitation_probability": round(prob, 1) if prob is not None else None,
            "rainy": _is_rainy(code, prob),
        })
    return days


def check_weather_rate_limit(key: str) -> bool:
    """天气查询限流（默认 12 次/分钟，按会话或客户端维度）。"""
    _WEATHER_LIMITER.max_events = max(1, int(getattr(config, "WEATHER_RATE_PER_MIN", 12)))
    return _WEATHER_LIMITER.allow(str(key or "anonymous"))


def fetch_forecast(
    latitude: float,
    longitude: float,
    target_date: Optional[str] = None,
    client: Optional[httpx.Client] = None,
    force_refresh: bool = False,
    rate_limit_key: Optional[str] = None,
    basis: str = "session_coordinates",
) -> dict[str, Any]:
    """按坐标查询 7 天预报；任一异常统一转 WeatherUnavailable，绝不编造天气。"""
    coords = validate_coordinates({"lon": longitude, "lat": latitude})
    if rate_limit_key is not None and not check_weather_rate_limit(rate_limit_key):
        raise WeatherUnavailable("rate_limited", "天气查询已达限流上限，请稍后再试")
    _check_external_gate()

    target = None
    if target_date:
        try:
            target = date_type.fromisoformat(str(target_date)).isoformat()
        except ValueError as exc:
            raise ValueError(f"出行日期格式应为 YYYY-MM-DD: {target_date}") from exc

    ttl = max(0, int(getattr(config, "WEATHER_CACHE_TTL_SECONDS", 1800)))
    cache_key = (coords["lat"], coords["lon"], target)
    # 离线注入假传输时禁用缓存，保证每个场景真实经过当前 FakeWeatherTransport
    use_cache = ttl > 0 and httpx.Client is _DEFAULT_HTTPX_CLIENT
    if use_cache and not force_refresh:
        with _LOCK:
            cached = _CACHE.get(cache_key)
        if cached and time.time() - cached["_ts"] < ttl:
            result = copy.deepcopy(cached["data"])
            result["from_cache"] = True
            return result

    timeout = float(getattr(config, "WEATHER_TIMEOUT_SECONDS", 5.5))
    max_bytes = int(getattr(config, "WEATHER_MAX_RESPONSE_BYTES", 70000))
    params = {
        "latitude": coords["lat"],
        "longitude": coords["lon"],
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "precipitation_probability_max",
        "timezone": "Asia/Shanghai",
        "forecast_days": 7,
    }
    url = _resolve_base_url()
    if not url:
        raise WeatherUnavailable("misconfigured", "未配置天气服务地址")

    try:
        if client is not None:
            response = client.get(url, params=params, timeout=timeout)
        else:
            own_client = httpx.Client(timeout=timeout, follow_redirects=False)
            try:
                response = own_client.get(url, params=params, timeout=timeout)
            finally:
                # 离线注入的假客户端为测试夹具共享实例，不能在此关闭
                if httpx.Client is _DEFAULT_HTTPX_CLIENT:
                    own_client.close()
        if response.status_code != 200:
            raise WeatherUnavailable(
                "http_error", f"天气服务返回 HTTP {response.status_code}"
            )
        payload = _bounded_json(response, max_bytes)
    except WeatherUnavailable:
        raise
    except (httpx.TimeoutException, TimeoutError) as exc:
        raise WeatherUnavailable("timeout", "天气查询超时") from exc
    except (httpx.HTTPError, RuntimeError, OSError, ValueError) as exc:
        raise WeatherUnavailable("upstream_error", "天气服务不可用") from exc

    days = _normalize_daily(payload)
    if target is not None:
        selected = next((d for d in days if d["date"] == target), None)
        if selected is None:
            raise WeatherUnavailable(
                "date_out_of_range", "出行日期不在 7 天预报窗口内"
            )
    elif _today_cn() in {d["date"] for d in days}:
        selected = next(d for d in days if d["date"] == _today_cn())
    else:
        selected = days[0]

    result = {
        "provider": "Open-Meteo",
        "source": "Open-Meteo 7 天预报",
        "source_ref": url,
        "collected_at": _now_iso(),
        "published_at": None,  # 上游未返回发布时间，保持空值，不拿采集时间冒充
        "data_time": selected["date"],
        "coordinate_basis": basis,
        "latitude": coords["lat"],
        "longitude": coords["lon"],
        "days": len(days),
        "daily": days,
        "date": selected["date"],
        "weather_code": selected["weather_code"],
        "label": selected["label"],
        "high": selected["high"],
        "low": selected["low"],
        "precipitation_probability": selected["precipitation_probability"],
        "rainy": selected["rainy"],
        "from_cache": False,
    }
    if use_cache:
        with _LOCK:
            if len(_CACHE) >= CACHE_MAX_ENTRIES:
                _CACHE.clear()
            _CACHE[cache_key] = {"data": copy.deepcopy(result), "_ts": time.time()}
    return result


# ---------------------------------------------------------------------------
# 手动晴雨预览兜底 & 雨天备选（data-model.md §1.weather_backup）
# ---------------------------------------------------------------------------

def build_manual_preview(reason: Optional[str] = None, city: Optional[str] = None) -> dict:
    """预报不可用时的手动晴雨预览入口，不编造任何实时天气数据。"""
    return {
        "is_manual": True,
        "available": False,
        "condition": None,
        "notice": FALLBACK_NOTICE,
        "reason": reason,
        "city": city,
        "options": [
            {"condition": "sunny", "label": "按晴天预览", "rainy": False,
             "weather_source": "manual_input"},
            {"condition": "rainy", "label": "按雨天预览", "rainy": True,
             "weather_source": "manual_input"},
        ],
    }


def build_manual_condition(condition: str, reason: Optional[str] = None) -> dict:
    """用户手动选择晴/雨后的预览条件；绝不填充温度或降水概率。"""
    cond = str(condition or "").strip().lower()
    if cond not in MANUAL_CONDITIONS:
        raise ValueError(f"手动晴雨预览仅支持 {MANUAL_CONDITIONS}: {condition}")
    return {
        "is_manual": True,
        "available": False,
        "condition": cond,
        "is_rainy": cond == "rainy",
        "label": f"用户手动选择：{'雨天' if cond == 'rainy' else '晴天'}（非实时预报）",
        "weather_code": None,
        "high": None,
        "low": None,
        "precipitation_probability": None,
        "collected_at": _now_iso(),
        "reason": reason,
        "notice": "手动晴雨预览，不代表实时天气；不提供未经验证的温度或降水概率。",
    }


def _indoor_alternatives_from_db(city: str, used_names: set[str]) -> list[dict]:
    """只读查询同城市室内地点；缺列或库不存在时诚实返回空列表。"""
    if not city or not db.DB_PATH.exists():
        return []
    try:
        with db.connect() as conn:
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(attractions)")}
            if "indoor_outdoor" not in cols:
                return []
            rows = conn.execute(
                "SELECT name, city, indoor_outdoor FROM attractions "
                "WHERE city=? AND indoor_outdoor='indoor' ORDER BY id",
                (city,),
            ).fetchall()
    except Exception:
        return []
    return [
        {"name": r["name"], "city": r["city"], "indoor_outdoor": "indoor"}
        for r in rows if r["name"] not in used_names
    ]


def preview_weather_backup(
    itinerary: Optional[dict[str, Any]],
    condition: Optional[str],
    indoor_alternatives: Optional[dict[Any, str]] = None,
    reason: Optional[str] = None,
) -> dict[str, Any]:
    """生成雨天备选预览；不修改主行程，``adopted`` 恒为 False。"""
    src_stops = copy.deepcopy((itinerary or {}).get("stops") or [])
    cond = str(condition or "").strip().lower() or None
    if cond is not None and cond not in MANUAL_CONDITIONS:
        raise ValueError(f"天气条件仅支持 {MANUAL_CONDITIONS}: {condition}")

    is_rainy = cond == "rainy"
    preview_stops = copy.deepcopy(src_stops)
    substitutes_used: list[dict[str, str]] = []
    if is_rainy and preview_stops:
        used_names = {str(s.get("name")) for s in src_stops if isinstance(s, dict)}
        alt_map = indoor_alternatives or {}
        for idx, stop in enumerate(preview_stops):
            if not isinstance(stop, dict) or stop.get("indoor_outdoor") != "outdoor":
                continue
            city = stop.get("city") or (itinerary or {}).get("city") or ""
            key = (stop.get("name"), city)
            alt_name = alt_map.get(key) or alt_map.get(stop.get("name"))
            alt_record = None
            if alt_name:
                alt_record = {"name": alt_name, "city": city, "indoor_outdoor": "indoor"}
            else:
                candidates = _indoor_alternatives_from_db(city, used_names)
                if candidates:
                    alt_record = candidates[0]
            if alt_record:
                used_names.add(alt_record["name"])
                substitutes_used.append({
                    "from": str(stop.get("name")),
                    "to": alt_record["name"],
                    "city": city,
                })
                preview_stops[idx] = {
                    **stop,
                    "original_name": stop.get("name"),
                    "name": alt_record["name"],
                    "indoor_outdoor": "indoor",
                    "substitute_source": "same_city_indoor_catalog",
                }
            else:
                preview_stops[idx] = {
                    **stop,
                    "substitute_found": False,
                    "rainy_note": "同城市未登记室内备选，未自动替换",
                }

    return {
        "adopted": False,
        "condition": cond,
        "is_manual": bool(reason),
        "reason": reason or ("雨天室内备选预览，需用户采纳后才替换主行程" if is_rainy
                             else "晴天备选预览，主行程不变更"),
        "original_stops": src_stops,
        "preview_stops": preview_stops,
        "changed": preview_stops != src_stops,
        "substitutes_used": substitutes_used,
        "decided_at": None,
    }


def adopt_weather_backup(
    itinerary: Optional[dict[str, Any]],
    backup: Optional[dict[str, Any]],
    weather_backup_adopted: Any = None,
) -> dict[str, Any]:
    """仅用户显式采纳后把雨天备选替换进主行程；否则主行程保持不变。

    返回新的行程字典（深拷贝），永不就地修改传入的 ``itinerary``。
    """
    result = copy.deepcopy(itinerary or {})
    preview = backup or result.get("weather_backup") or {}
    if isinstance(preview, dict) and "preview" in preview and "preview_stops" not in preview:
        preview = preview["preview"]
    preview = copy.deepcopy(preview) if isinstance(preview, dict) else {}

    if weather_backup_adopted is None:
        adopted = bool(preview.get("adopted", False))
    elif isinstance(weather_backup_adopted, str):
        adopted = weather_backup_adopted.strip().lower() in ("1", "true", "yes", "adopt")
    else:
        adopted = bool(weather_backup_adopted)

    require_adopt = getattr(config, "WEATHER_BACKUP_REQUIRES_ADOPT", True)
    effective_adopt = adopted and (not require_adopt or adopted)
    changed = False
    if effective_adopt and preview.get("preview_stops") is not None:
        result["stops"] = copy.deepcopy(preview["preview_stops"])
        changed = True

    record = {
        "adopted": effective_adopt,
        "condition": preview.get("condition"),
        "changed": changed,
        "preview_stops": copy.deepcopy(preview.get("preview_stops") or []),
        "original_stops": copy.deepcopy(preview.get("original_stops") or result.get("stops") or []),
        "substitutes_used": copy.deepcopy(preview.get("substitutes_used") or []),
        "not_adopted_note": None if effective_adopt else "未采纳雨天备选，主行程不变",
        "decided_at": _now_iso() if weather_backup_adopted is not None else None,
    }
    result["weather_backup"] = record
    return result


# ---------------------------------------------------------------------------
# 统一入口：weather_context（contracts §1.3）
# ---------------------------------------------------------------------------

def build_weather_context(
    session_id: str = "",
    date: Optional[str] = None,
    coordinates: Optional[dict[str, float]] = None,
    source: str = "manual_input",
    city_hint: Optional[str] = None,
    city: Optional[str] = None,
    itinerary: Optional[dict[str, Any]] = None,
    manual_condition: Optional[str] = None,
    force_refresh: bool = False,
    user_id: Optional[str] = None,
    client: Optional[httpx.Client] = None,
    indoor_alternatives: Optional[dict[Any, str]] = None,
) -> dict[str, Any]:
    """按会话级坐标与出行时段组装 weather_context 与雨天备选预览。"""
    cond = str(manual_condition or "").strip().lower() or None
    if cond is not None and cond not in MANUAL_CONDITIONS:
        raise ValueError(f"手动晴雨预览仅支持 {MANUAL_CONDITIONS}: {manual_condition}")

    loc = resolve_location(
        session_id=session_id, coordinates=coordinates, source=source,
        city_hint=city_hint, city=city, user_id=user_id,
    )
    sid = str(session_id or "").strip()
    rate_key = sid or (f"{loc['coordinates']}" if loc["coordinates"] else "anonymous")
    rate_ok = check_weather_rate_limit(rate_key)

    base = {
        "session_id": sid or None,
        "date": date,
        "coordinates": loc["coordinates"],
        "location_source": loc["location_source"],
        "city_hint": loc["city_hint"],
        "coordinate_basis": loc["basis"],
        "available": False,
        "rate_limited": not rate_ok,
        "is_manual": False,
        "condition": cond,
        "is_rainy": (cond == "rainy") if cond else None,
        "label": None,
        "forecast": None,
        "daily": [],
        "reason": None,
        "manual_preview": None,
        "weather_backup": None,
        "main_itinerary_unchanged": True,
    }

    def _fallback(reason: str, status: str) -> dict[str, Any]:
        out = dict(base)
        out["status"] = status
        out["reason"] = reason
        manual = build_manual_preview(reason=reason, city=city_hint or city)
        out["manual_preview"] = manual
        if cond:
            out["is_manual"] = True
            out["label"] = f"用户手动选择：{'雨天' if cond == 'rainy' else '晴天'}（非实时预报）"
        out["weather_backup"] = preview_weather_backup(
            itinerary, cond, indoor_alternatives=indoor_alternatives, reason=reason
        )
        return out

    if not getattr(config, "WEATHER_MANUAL_FALLBACK_ENABLED", True):
        out = dict(base)
        out["status"] = "manual_fallback_disabled"
        out["reason"] = "手动晴雨预览已关闭"
        out["weather_backup"] = preview_weather_backup(
            itinerary, cond, indoor_alternatives=indoor_alternatives,
            reason=out["reason"]
        )
        return out

    if not rate_ok:
        return _fallback("天气查询已达限流上限，请稍后再试", "rate_limited")
    if loc["coordinates"] is None:
        return _fallback("未提供有效坐标，且无可用城市代表点", "no_coordinates")

    try:
        forecast = fetch_forecast(
            latitude=loc["coordinates"]["lat"],
            longitude=loc["coordinates"]["lon"],
            target_date=date,
            client=client,
            force_refresh=force_refresh,
            basis=loc["basis"],
        )
    except WeatherUnavailable as exc:
        return _fallback(exc.message, exc.reason)

    selected_day = forecast["daily"][0]
    effective_cond = cond or ("rainy" if selected_day["rainy"] else "sunny")
    out = dict(base)
    out.update({
        "status": "ok",
        "available": True,
        "date": forecast["date"],
        "condition": effective_cond,
        "is_rainy": selected_day["rainy"] if cond is None else (cond == "rainy"),
        "is_manual": bool(cond),
        "label": f"用户手动选择：{'雨天' if cond == 'rainy' else '晴天'}（非实时预报）"
                 if cond else selected_day["label"],
        "forecast": forecast,
        "daily": forecast["daily"],
        "manual_preview": build_manual_preview(city=city_hint or city),
        "reason": "手动晴雨预览覆盖实时预报（非实时天气）" if cond else None,
    })
    out["weather_backup"] = preview_weather_backup(
        itinerary, effective_cond, indoor_alternatives=indoor_alternatives,
        reason=out["reason"],
    )
    return out


def get_weather_context(
    coordinates: Any = None,
    travel_date: Optional[str] = None,
    session_id: str = "",
    source: str = "manual_input",
    city_hint: Optional[str] = None,
    city: Optional[str] = None,
    itinerary: Optional[dict[str, Any]] = None,
    manual_condition: Optional[str] = None,
    force_refresh: bool = False,
    user_id: Optional[str] = None,
    client: Optional[httpx.Client] = None,
    indoor_alternatives: Optional[dict[Any, str]] = None,
) -> dict[str, Any]:
    """便捷入口：首参可为坐标 dict/(lon, lat)，或 session_id 字符串。

    兼容 ``get_weather_context(coordinates, travel_date="YYYY-MM-DD")`` 与
    ``get_weather_context(coordinates, "YYYY-MM-DD")`` 两种调用，并委托给
    :func:`build_weather_context` 完成完整校验与降级。
    """
    explicit_coords = None
    effective_sid = str(session_id or "").strip()
    if isinstance(coordinates, (dict, list, tuple)):
        explicit_coords = validate_coordinates(coordinates)
    elif isinstance(coordinates, str) and coordinates.strip():
        effective_sid = coordinates.strip()
    return build_weather_context(
        session_id=effective_sid,
        date=travel_date,
        coordinates=explicit_coords,
        source=source,
        city_hint=city_hint,
        city=city,
        itinerary=itinerary,
        manual_condition=manual_condition,
        force_refresh=force_refresh,
        user_id=user_id,
        client=client,
        indoor_alternatives=indoor_alternatives,
    )


# 兼容别名（供服务层与测试按语义调用）
query_weather = get_weather_context
get_weather = get_weather_context
forecast = fetch_forecast
get_session_location = get_session_coordinates
set_session_location = set_session_coordinates
clear_session_location = clear_session_coordinates
query_forecast = fetch_forecast
get_forecast = fetch_forecast
build_backup_preview = preview_weather_backup
apply_weather_backup = adopt_weather_backup
