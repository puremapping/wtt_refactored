"""高德 Web 服务步行路径规划适配器（按需增强，默认零联网）。

门禁：
- 密钥仅从 PRECISE_ROUTE_API_KEY 读取，绝不读取或回退到其他密钥变量。
- 只发送相邻有向路段的 GCJ-02 坐标（经度在前、纬度在后、6 位小数），
  不发送画像、聊天、身份或任何额外业务字段。
- 单次超时 ≤3 秒、响应体 ≤70KB、真实请求总数硬上限 3 次、无自动重试。
- 任何日志、错误体、异常栈与事件摘要均脱敏：不输出密钥、带 key 的 URL 或响应正文。
- 公开来源固定「高德路线」；内部 provider 键与内部 route_id 不作为公开凭证。
"""
from __future__ import annotations

import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from app.services.route_estimate import PUBLIC_SOURCE_NAMES, RouteEstimate, RouteLeg

WALKING_URL = "https://restapi.amap.com/v3/direction/walking"
PROVIDER_KEY = "amap"
PUBLIC_SOURCE = PUBLIC_SOURCE_NAMES[PROVIDER_KEY]  # 固定「高德路线」
MAX_TIMEOUT_S = 3.0
MAX_RESPONSE_BYTES = 70_000
MAX_REQUESTS = 3

# 全部对外可见错误文案均取自此固定表，避免携带响应体、URL 或密钥。
SAFE_REASONS = {
    "missing_key": "未配置精准路线密钥，已退回参考档",
    "bad_coords": "路段坐标非法，已退回参考档",
    "budget": "真实路线请求预算已用尽，已退回参考档",
    "network": "路线服务请求失败或超时，已退回参考档",
    "status": "路线服务非成功响应，已退回参考档",
    "body_limit": "路线服务响应超出上限，已退回参考档",
    "format": "路线服务响应格式非法，已退回参考档",
    "values": "路线服务返回非法数值，已退回参考档",
}
_SECRET_QUERY = re.compile(r"(?i)([?&;\s]key=)[^&\s\"'<>]+")


class AmapRouteError(Exception):
    """脱敏后的适配器异常；只承载固定安全文案，不链式保留底层异常。"""


class HttpStatusError(AmapRouteError):
    """仅携带整数 HTTP 状态码，不携带错误正文或 URL。"""

    def __init__(self, status: int):
        super().__init__(SAFE_REASONS["status"])
        self.status = int(status)


def redact_secrets(text, *secrets: str) -> str:
    """兜底脱敏：抹除已知密钥、带 key= 的查询参数及隐藏凭证形态。"""
    if not isinstance(text, str):
        return ""
    out = text
    for secret in secrets:
        if isinstance(secret, str) and len(secret) >= 6:
            out = re.sub(re.escape(secret), "[REDACTED]", out, flags=re.IGNORECASE)
    return _SECRET_QUERY.sub(r"\1[REDACTED]", out)


@dataclass(frozen=True)
class TransportResponse:
    body: bytes
    status: int
    elapsed_ms: float


class RouteTransport(Protocol):
    def fetch(self, url: str, params: dict[str, str], *,
              timeout_s: float, max_bytes: int) -> TransportResponse:
        """执行单次 HTTP GET；超时、非 200 或超限必须抛异常，不重试。"""
        ...


class UrllibTransport:
    """标准库真实传输：单次请求、严格超时与响应上限、异常完全脱敏。"""

    def __init__(self, *, max_calls: int = MAX_REQUESTS):
        self.max_calls = max(1, min(int(max_calls), MAX_REQUESTS))
        self.call_count = 0

    def fetch(self, url: str, params: dict[str, str], *,
              timeout_s: float, max_bytes: int) -> TransportResponse:
        if self.call_count >= self.max_calls:
            raise AmapRouteError(SAFE_REASONS["budget"])
        self.call_count += 1
        started = time.monotonic()
        deadline = started + min(max(float(timeout_s), 0.1), MAX_TIMEOUT_S)
        query = urllib.parse.urlencode(params)
        request = urllib.request.Request(f"{url}?{query}", method="GET")
        safe_error = ""
        status_error: int | None = None
        body = b""
        status = 0
        try:
            with urllib.request.urlopen(request, timeout=deadline - started) as response:
                status = int(getattr(response, "status", 200) or 200)
                if status != 200:
                    # 读取响应头后立即判定非 200，不读取错误正文，统一降级。
                    status_error = status
                else:
                    chunks: list[bytes] = []
                    total = 0
                    while True:
                        if time.monotonic() > deadline:
                            raise AmapRouteError(SAFE_REASONS["network"])
                        chunk = response.read(min(8192, max_bytes + 1 - total))
                        if not chunk:
                            break
                        total += len(chunk)
                        chunks.append(chunk)
                        if total > max_bytes:
                            raise AmapRouteError(SAFE_REASONS["body_limit"])
                    body = b"".join(chunks)
        except AmapRouteError as exc:
            safe_error = str(exc)  # 固定安全文案
        except urllib.error.HTTPError as exc:
            # 只在 except 块内取整数状态码，绝不触碰 .url / .fp 等敏感属性；
            # 退出 except 块后再构造异常，避免 __context__ 持有带密钥的 HTTPError。
            status_error = int(exc.code)
        except Exception:
            # 原始异常正文可能含带 key 的完整 URL，整条链丢弃。
            safe_error = SAFE_REASONS["network"]
        if status_error is not None:
            raise HttpStatusError(status_error)
        if safe_error:
            # 在 except 块之外抛出，避免 __context__ 携带含密钥的底层异常。
            raise AmapRouteError(safe_error)
        return TransportResponse(
            body=body, status=status,
            elapsed_ms=round((time.monotonic() - started) * 1000, 1),
        )


@dataclass(frozen=True)
class RequestEvent:
    """脱敏的调用审计记录：不含 URL、密钥、响应正文或异常栈。"""

    seq: int
    origin: str
    destination: str
    http_status: int | None
    response_bytes: int
    elapsed_ms: float
    outcome: str                 # "ok" | "fallback"
    reason: str = ""
    distance_m: float | None = None
    duration_s: float | None = None


def _coord_text(point) -> str:
    if not isinstance(point, (tuple, list)) or len(point) != 2:
        raise AmapRouteError(SAFE_REASONS["bad_coords"])
    lon, lat = point
    if type(lon) not in (int, float) or type(lat) not in (int, float):
        raise AmapRouteError(SAFE_REASONS["bad_coords"])
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise AmapRouteError(SAFE_REASONS["bad_coords"])
    if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
        raise AmapRouteError(SAFE_REASONS["bad_coords"])
    # 高德 GCJ-02：经度在前、纬度在后、6 位小数。
    return "%.6f,%.6f" % (lon, lat)


def _number(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise AmapRouteError(SAFE_REASONS["values"])
    try:
        number = float(str(value).strip())
    except ValueError:
        # JSONDecodeError 是 ValueError 子类，.doc 可含响应正文；
        # 退出 except 块后再抛出，避免 __context__ 持有原始异常。
        number = None
    if number is None or not math.isfinite(number):
        raise AmapRouteError(SAFE_REASONS["values"])
    return number


class AmapRouteProvider:
    """高德步行路线 provider；可注入假传输做离线契约验证。"""

    def __init__(self, *, api_key: str | None = None,
                 transport: RouteTransport | None = None,
                 base_url: str = WALKING_URL,
                 timeout_s: float = MAX_TIMEOUT_S,
                 max_response_bytes: int = MAX_RESPONSE_BYTES,
                 max_requests: int = MAX_REQUESTS):
        # 唯一允许读取的密钥来源；不读 AMAP_KEY 或其他配置键。
        self._api_key = (
            api_key if api_key is not None else os.environ.get("PRECISE_ROUTE_API_KEY", "")
        ).strip()
        self._max_requests = max(1, min(int(max_requests), MAX_REQUESTS))
        self._transport = transport or UrllibTransport(max_calls=self._max_requests)
        self._base_url = base_url
        self._timeout_s = min(max(float(timeout_s), 0.1), MAX_TIMEOUT_S)
        self._max_response_bytes = min(max(int(max_response_bytes), 1024), MAX_RESPONSE_BYTES)
        self._requests = 0
        self.events: list[RequestEvent] = []

    @property
    def request_count(self) -> int:
        return self._requests

    def estimate(self, leg: RouteLeg, *, timeout_s: float = MAX_TIMEOUT_S) -> RouteEstimate:
        effective_timeout = min(max(float(timeout_s), 0.1), MAX_TIMEOUT_S)
        origin, destination = _coord_text(leg.origin), _coord_text(leg.destination)
        if not self._api_key:
            raise AmapRouteError(SAFE_REASONS["missing_key"])
        if self._requests >= self._max_requests:
            raise AmapRouteError(SAFE_REASONS["budget"])
        self._requests += 1
        seq = self._requests
        params = {"origin": origin, "destination": destination, "key": self._api_key}
        status: int | None = None
        size = 0
        elapsed = 0.0
        failure_reason = ""
        try:
            response = self._transport.fetch(
                self._base_url, params,
                timeout_s=effective_timeout, max_bytes=self._max_response_bytes,
            )
            status, size, elapsed = response.status, len(response.body), response.elapsed_ms
            distance_m, duration_s = self._parse(response.body)
        except AmapRouteError as err:
            status = getattr(err, "status", status)
            failure_reason = redact_secrets(str(err), self._api_key)
        except Exception:
            # 假传输或底层意外异常同样脱敏，不保留原始异常文本/栈。
            failure_reason = SAFE_REASONS["network"]
        if failure_reason:
            self._record(seq, origin, destination, status, size, elapsed,
                         "fallback", failure_reason)
            # 在 except 块之外抛出，避免 __context__ 携带含密钥的底层异常。
            raise AmapRouteError(failure_reason)
        self._record(seq, origin, destination, status, size, elapsed, "ok", "",
                     distance_m, duration_s)
        # display_source 为公开材料；route_id 与 public_route_id 留空，
        # 公开出处标记为 local_leg，绝不把内部 ID 冒充公开凭证。
        return RouteEstimate(
            distance_m, duration_s, PROVIDER_KEY, "",
            display_source=PUBLIC_SOURCE, public_route_id="",
        )

    def _record(self, seq, origin, destination, status, size, elapsed,
                outcome, reason="", distance_m=None, duration_s=None) -> None:
        self.events.append(RequestEvent(
            seq=seq, origin=origin, destination=destination,
            http_status=status, response_bytes=size, elapsed_ms=elapsed,
            outcome=outcome, reason=redact_secrets(reason, self._api_key),
            distance_m=distance_m, duration_s=duration_s,
        ))

    @staticmethod
    def _parse(body: bytes) -> tuple[float, float]:
        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            # JSONDecodeError.doc / UnicodeDecodeError.object 可含响应正文；
            # 只记录固定安全文案并在退出 except 块后抛出。
            parse_ok = False
            payload = None
        else:
            parse_ok = True
        if not parse_ok:
            raise AmapRouteError(SAFE_REASONS["format"])
        if not isinstance(payload, dict) or str(payload.get("status")) != "1":
            raise AmapRouteError(SAFE_REASONS["status"])
        route = payload.get("route")
        paths = route.get("paths") if isinstance(route, dict) else None
        if not isinstance(paths, list) or not paths or not isinstance(paths[0], dict):
            raise AmapRouteError(SAFE_REASONS["format"])
        path = paths[0]
        distance_m = _number(path.get("distance"))
        duration_s = _number(path.get("duration"))
        if not (0 < distance_m <= 1_000_000 and 0 < duration_s <= 86_400):
            raise AmapRouteError(SAFE_REASONS["values"])
        return distance_m, duration_s
