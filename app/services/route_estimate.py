"""确定性参考用时与可注入路线增强；默认零联网、零配置读取。

适配器必须自行落实 timeout_s、限流、响应上限与服务许可约束。
外部结果只调整已选站点的时间线，不把排序委托给模型。
"""
import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from app.services import itinerary as itin

FALLBACK_NOTE = "精准路线未配置或不可用，已使用用时参考档（非实时导航结果）"

# 内部 provider 键与公开出处分层：内部键仅用于缓存/校验，不进入公开响应。
# 已知内部键的公开展示名固定，不由外部输入或响应内容覆盖。
PUBLIC_SOURCE_NAMES = {"amap": "高德路线"}
GENERIC_PRECISE_SOURCE = "外部精准路线"


@dataclass(frozen=True)
class RouteLeg:
    origin: tuple[float, float]       # (lon, lat)，调用方须先对齐坐标系
    destination: tuple[float, float]


@dataclass(frozen=True)
class RouteEstimate:
    distance_m: float
    duration_s: float
    source: str                    # 内部 provider 键，绝不原样透传公开响应
    route_id: str = ""             # 内部路段标识，不直接公开
    display_source: str = ""       # 适配器显式声明的安全展示来源名
    public_route_id: str = ""      # 适配器显式声明的安全公开引用


class RouteProvider(Protocol):
    def estimate(self, leg: RouteLeg, *, timeout_s: float) -> RouteEstimate:
        """返回有向路段米数、秒数及来源；超时、配额不足或不可达时抛出异常。"""
        ...


def straight_line(leg: RouteLeg) -> RouteEstimate:
    meters = itin.haversine(*leg.origin, *leg.destination)
    # 保留原管线逐段向下取整分钟数的口径，非道路里程或实时导航。
    minutes = int(meters / 1000 * itin.TRAVEL_MINUTES_PER_KM)
    return RouteEstimate(meters, minutes * 60, "haversine")


def _positive(value, limit):
    return type(value) in (int, float) and 0 < value <= limit


def _safe_public_text(value, internal_key):
    """仅接受显式声明且不含内部键/链接/凭证形态的短文本。"""
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text or len(text) > 64 or any(ord(c) < 32 for c in text):
        return ""
    if not all(c.isalnum() or c in "-_·." for c in text):
        return ""
    if internal_key and internal_key.lower() in text.lower():
        return ""
    return text


def public_leg_provenance(result: RouteEstimate, *, stop_order: int) -> dict:
    """把内部估计转换为受限公开出处；无安全引用时诚实标 local_leg。"""
    key = result.source.strip()
    source = (PUBLIC_SOURCE_NAMES.get(key.lower())
              or _safe_public_text(result.display_source, key)
              or GENERIC_PRECISE_SOURCE)
    ref = _safe_public_text(result.public_route_id, key)
    return {
        "source": source,
        "route_id": ref or "local-leg-%d" % stop_order,
        "id_basis": "public_ref" if ref else "local_leg",
        "stop_order": stop_order,
        "time_basis": itin.PRECISE_ROUTE_BASIS,
    }


class RouteEstimator:
    """成功路段有界 LRU；失败不缓存，有向路段分别查询。

    本类不构建真实 provider，不读取密钥。相同输入与相同 provider 快照
    得到相同结果；实时 provider 本身的变化须由其公开出处与引用标识。
    """

    def __init__(self, provider: RouteProvider | None = None, *,
                 cache_size: int = 512, timeout_s: float = 3.0):
        @lru_cache(maxsize=cache_size)
        def lookup(leg):
            result = provider.estimate(leg, timeout_s=timeout_s)
            if not (isinstance(result, RouteEstimate)
                    and _positive(result.distance_m, 1_000_000)
                    and _positive(result.duration_s, 86_400)
                    and isinstance(result.source, str) and result.source.strip()
                    and result.source != "haversine"
                    and isinstance(result.route_id, str)):
                raise ValueError("无效路段")
            return result

        self._lookup = lookup if provider is not None else None

    def estimate(self, leg: RouteLeg) -> RouteEstimate:
        if self._lookup is not None and leg.origin != leg.destination:
            try:
                return self._lookup(leg)
            except Exception:
                # 不记录可能含凭证或用户坐标的异常正文。
                pass
        return straight_line(leg)

    def apply(self, plan: itin.Itinerary, *, origin=None) -> None:
        """按出发地→首站→后续站重算预算，逐段失败自动降级。

        origin 接受 data-model.md 的 coordinates 对象。缺省使用 plan.origin；
        不读取会话/画像/数据库，不静默保存或外发未注入的用户位置。
        """
        start = itin.normalize_origin(origin) if origin is not None else plan.origin
        start = itin.normalize_origin(start)
        plan.origin = start
        plan.time_basis = itin.TIME_BASIS_REFERENCE
        plan.precise_route = None
        plan.route_fallback = self._lookup is None
        plan.route_note = FALLBACK_NOTE if plan.route_fallback else itin.REFERENCE_TIME_NOTE
        if not plan.stops:
            return

        clock = itin.START_MINUTES
        deadline = clock + plan.hours * 60
        total_km = 0.0
        previous = start
        precise_legs = []
        for index, stop in enumerate(plan.stops):
            result = None
            if previous is not None:
                leg = RouteLeg(previous, (stop.lon, stop.lat))
                result = self.estimate(leg)
            travel_min = math.ceil(result.duration_s / 60) if result else 0
            if result and result.source == "haversine" and previous != (stop.lon, stop.lat):
                plan.route_fallback = True
                plan.route_note = FALLBACK_NOTE
            # 无出发地时保留既有「首站 9:00」口径；有出发地则首段也计预算。
            if previous is not None and clock + travel_min + stop.duration_min > deadline:
                del plan.stops[index:]
                break
            clock += travel_min
            stop.arrive = "%02d:%02d" % divmod(clock, 60)
            stop.order = index + 1
            clock += stop.duration_min
            if result:
                total_km += result.distance_m / 1000
                if result.source != "haversine":
                    precise_legs.append(public_leg_provenance(result, stop_order=index + 1))
            previous = (stop.lon, stop.lat)

        if precise_legs:
            # 混合结果也逐段显式标注公开出处，不能把已采用的精准用时冒充参考值。
            plan.precise_route = {
                "source": "/".join(dict.fromkeys(p["source"] for p in precise_legs)),
                "route_id": "|".join(p["route_id"] for p in precise_legs),
                "time_basis": itin.PRECISE_ROUTE_BASIS,
                "legs": precise_legs, "partial": plan.route_fallback,
            }
            if not plan.route_fallback:
                plan.route_note = itin.PRECISE_ROUTE_NOTE
        plan.total_distance_km = total_km
        plan.risks.clear()
        itin._assess_risks(plan)
