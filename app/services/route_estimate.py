"""按行程顺序估算路段。默认不联网，适配器负责执行传入的超时。"""
import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from app.services import itinerary as itin


@dataclass(frozen=True)
class RouteLeg:
    origin: tuple[float, float]       # (lon, lat)
    destination: tuple[float, float]


@dataclass(frozen=True)
class RouteEstimate:
    distance_m: float
    duration_s: float
    source: str


class RouteProvider(Protocol):
    def estimate(self, leg: RouteLeg, *, timeout_s: float) -> RouteEstimate:
        """返回有向路段的米数与秒数。超时或不可达时抛出异常。"""
        ...


def straight_line(leg: RouteLeg) -> RouteEstimate:
    meters = itin.haversine(*leg.origin, *leg.destination)
    # 保留原管线逐段向下取整的分钟数，避免改变预算边界。
    minutes = int(meters / 1000 * itin.TRAVEL_MINUTES_PER_KM)
    return RouteEstimate(meters, minutes * 60, "haversine")


def _positive(value, limit):
    return type(value) in (int, float) and 0 < value <= limit


class RouteEstimator:
    """单个 provider 共享有界 LRU。缓存只含成功结果，反向路段单独查询。"""

    def __init__(self, provider: RouteProvider | None = None, *,
                 cache_size: int = 512, timeout_s: float = 3.0):
        @lru_cache(maxsize=cache_size)
        def lookup(leg):
            result = provider.estimate(leg, timeout_s=timeout_s)
            # 单城一日行程的防御界限，拦截单位错误、非有限值及异常长路段。
            if not (isinstance(result, RouteEstimate)
                    and _positive(result.distance_m, 1_000_000)
                    and _positive(result.duration_s, 86_400)
                    and isinstance(result.source, str) and result.source.strip()):
                raise ValueError("无效路段")
            return result

        self._lookup = lookup if provider is not None else None

    def estimate(self, leg: RouteLeg) -> RouteEstimate:
        if self._lookup is not None and leg.origin != leg.destination:
            try:
                return self._lookup(leg)
            except Exception:
                # 适配器错误只影响当前路段，不记录可能含凭证的异常正文。
                pass
        return straight_line(leg)

    def apply(self, plan: itin.Itinerary) -> None:
        """在已选站点上重排时间线，叙述和持久化均使用同一份结果。"""
        if self._lookup is None or len(plan.stops) < 2:
            return

        clock = itin.START_MINUTES + plan.stops[0].duration_min
        deadline = itin.START_MINUTES + plan.hours * 60
        total_km = 0.0
        for index in range(1, len(plan.stops)):
            prev, stop = plan.stops[index - 1], plan.stops[index]
            leg = RouteLeg((prev.lon, prev.lat), (stop.lon, stop.lat))
            result = self.estimate(leg)
            clock += math.ceil(result.duration_s / 60)
            if clock + stop.duration_min > deadline:
                del plan.stops[index:]
                break
            stop.arrive = "%02d:%02d" % divmod(clock, 60)
            total_km += result.distance_m / 1000
            clock += stop.duration_min

        plan.total_distance_km = total_km
        plan.risks.clear()
        itin._assess_risks(plan)
