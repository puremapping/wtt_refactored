"""路线底座回归。所有适配器均为内存假实现。"""
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest

from app.services import itinerary as itin
from app.services.route_estimate import RouteEstimate, RouteEstimator, RouteLeg

A, B, C = (116.40, 39.90), (116.41, 39.91), (116.42, 39.92)
AB = RouteLeg(A, B)
OK = RouteEstimate(2200, 301, "fixture")


def test_cache_is_directional_bounded_and_per_provider():
    provider = Mock()
    provider.estimate.return_value = OK
    estimator = RouteEstimator(provider, cache_size=1, timeout_s=2)
    assert estimator.estimate(AB) == estimator.estimate(AB) == OK
    provider.estimate.assert_called_once_with(AB, timeout_s=2)
    estimator.estimate(RouteLeg(B, A))
    estimator.estimate(AB)
    assert provider.estimate.call_count == 3
    assert RouteEstimator().estimate(AB).source == "haversine"


@pytest.mark.parametrize("bad", [
    TimeoutError(), HTTPError("https://example.test", 503, "busy", {}, None),
    None, {}, RouteEstimate(10**9, 20, "bad"), RouteEstimate(1, 86401, "bad"),
    RouteEstimate(float("nan"), 20, "bad"), RouteEstimate(1, float("inf"), "bad"),
    RouteEstimate(True, 20, "bad"), RouteEstimate(1, -1, "bad"),
    RouteEstimate("1", 1, "bad"), RouteEstimate(0, 1, "bad"), RouteEstimate(1, 1, " "),
])
def test_failure_falls_back_without_poisoning_cache(bad):
    provider = Mock()
    provider.estimate.side_effect = [bad, OK]
    estimator = RouteEstimator(provider)
    meters = itin.haversine(*A, *B)
    assert estimator.estimate(AB) == RouteEstimate(
        meters, int(meters / 1000 * itin.TRAVEL_MINUTES_PER_KM) * 60, "haversine")
    assert estimator.estimate(AB) == OK


def _plan(hours=6):
    stops = [itin.Stop(str(i), "", "", "", *point, None, "", order=i, arrive="09:00")
             for i, point in enumerate((A, B, C), 1)]
    return itin.Itinerary("探索/新奇", hours, stops)


def test_mixed_legs_preserve_shape_and_recalculate_arrivals():
    plan = _plan()
    provider = Mock()
    provider.estimate.side_effect = [OK, TimeoutError()]
    RouteEstimator(provider).apply(plan)
    fallback_km = itin.haversine(*B, *C) / 1000
    assert plan.total_distance_km == pytest.approx(2.2 + fallback_km)
    assert plan.stops[1].arrive == "10:21"
    assert plan.stops[2].arrive == "11:%02d" % (
        36 + int(fallback_km * itin.TRAVEL_MINUTES_PER_KM))
    assert [c.args[0] for c in provider.estimate.call_args_list] == [AB, RouteLeg(B, C)]
    assert set(plan.to_dict()) == set(_plan().to_dict())


def test_over_budget_leg_is_not_counted_or_followed():
    plan = _plan(hours=3)
    provider = Mock()
    provider.estimate.return_value = RouteEstimate(10000, 1801, "fixture")
    RouteEstimator(provider).apply(plan)
    assert len(plan.stops) == 1
    assert plan.total_distance_km == 0
    assert provider.estimate.call_count == 1
