"""天气坐标归属回归；只使用临时库、签名测试身份与 ASGI 内存传输。"""
from __future__ import annotations

import copy
import time
from datetime import datetime, timezone

import pytest

from tests.fixtures_013 import _offline_guard, offline_config  # noqa: F401

COORDS = {"lon": 116.397, "lat": 39.918}
OTHER = {"lon": 104.066, "lat": 30.657}


@pytest.fixture()
def locations(tmp_db, offline_config):
    from app.core import db
    from app.services import weather
    from app.services.conversation import Conversation
    from app.services.conversation.store import _anon_put

    with db.connect() as conn:
        for uid in ("alice", "bob"):
            conn.execute(
                "INSERT INTO users (id,email,password_hash,nickname,created_at) VALUES (?,?,?,?,?)",
                (uid, uid + "@example.invalid", "unused", uid, "2026-12-29"),
            )
            conn.execute(
                "INSERT INTO sessions (id,user_id,created_at,profile) VALUES (?,?,?,?)",
                (uid + "-sid", uid, "2026-12-29", "{}"),
            )
    _anon_put(Conversation(session_id="anon-sid"))
    weather.reset_weather_state()
    yield weather
    weather.reset_weather_state()


@pytest.mark.parametrize("persist", [False, True])
def test_service_denies_all_foreign_unknown_and_anonymous_operations(locations, monkeypatch, persist):
    from app.core import config, db
    svc = locations
    monkeypatch.setattr(config, "SESSION_COORDINATES_PERSIST", persist)
    svc.set_session_coordinates("alice-sid", COORDS, user_id="alice")
    svc.set_session_coordinates("bob-sid", OTHER, user_id="bob")
    before = copy.deepcopy(svc._SESSION_LOCATIONS)
    with db.connect() as conn:
        persisted = [tuple(r) for r in conn.execute("SELECT * FROM session_locations")]
    errors = set()
    for sid, uid in (("alice-sid", "bob"), ("bob-sid", "alice"),
                     ("unknown", "bob"), ("alice-sid", None), ("unknown", None)):
        for operation in (
            lambda: svc.set_session_coordinates(sid, OTHER, user_id=uid),
            lambda: svc.get_session_coordinates(sid, user_id=uid),
            lambda: svc.clear_session_coordinates(sid, user_id=uid),
            lambda: svc.set_session_coordinates(sid, user_id=uid),
            lambda: svc.build_weather_context(session_id=sid, user_id=uid),
        ):
            with pytest.raises(svc.SessionLocationAccessDenied) as exc:
                operation()
            errors.add(str(exc.value))
            assert svc._SESSION_LOCATIONS == before
    assert errors == {"无法访问会话坐标"}
    with db.connect() as conn:
        assert [tuple(r) for r in conn.execute("SELECT * FROM session_locations")] == persisted
    assert svc.get_session_coordinates("alice-sid", "alice")["coordinates"] == COORDS
    assert svc.get_session_coordinates("bob-sid", "bob")["coordinates"] == OTHER
    # 缓存命中也必须每次重新检查真实会话归属。
    with db.connect() as conn:
        conn.execute("UPDATE sessions SET user_id='bob' WHERE id='alice-sid'")
    with pytest.raises(svc.SessionLocationAccessDenied):
        svc.get_session_coordinates("alice-sid", "alice")
    assert svc.get_session_coordinates("alice-sid", "bob") is None


@pytest.mark.parametrize("persist", [False, True])
@pytest.mark.parametrize("clear_kind", ["explicit", "set_none", "expiry"])
def test_owner_clear_and_expiry_never_reload_old_coordinates(locations, monkeypatch, persist, clear_kind):
    from app.core import config
    svc = locations
    monkeypatch.setattr(config, "SESSION_COORDINATES_PERSIST", persist)
    monkeypatch.setattr(config, "SESSION_COORDINATES_TTL_SECONDS", 60)
    clock = [time.time()]
    monkeypatch.setattr(svc.time, "time", lambda: clock[0])
    monkeypatch.setattr(svc, "_now_iso", lambda: datetime.fromtimestamp(clock[0], timezone.utc).isoformat())
    svc.set_session_coordinates("alice-sid", COORDS, user_id="alice")
    assert svc.get_session_coordinates("alice-sid", "alice")["coordinates"] == COORDS
    if persist:
        svc._SESSION_LOCATIONS.clear()
        assert svc.get_session_coordinates("alice-sid", "alice")["coordinates"] == COORDS
    if clear_kind == "explicit":
        assert svc.clear_session_coordinates("alice-sid", "alice")["cleared"]
    elif clear_kind == "set_none":
        assert svc.set_session_coordinates("alice-sid", user_id="alice")["cleared"]
    else:
        clock[0] += 61
    assert svc.get_session_coordinates("alice-sid", "alice") is None
    assert svc.get_session_coordinates("alice-sid", "alice") is None
    svc._SESSION_LOCATIONS.clear()
    assert svc.get_session_coordinates("alice-sid", "alice") is None


def test_anonymous_existing_memory_scope_and_expiry(locations, monkeypatch):
    from app.services.conversation import store
    svc = locations
    svc.set_session_coordinates("anon-sid", COORDS)
    assert svc.get_session_coordinates("anon-sid")["coordinates"] == COORDS
    with pytest.raises(svc.SessionLocationAccessDenied):
        svc.get_session_coordinates("anon-sid", "alice")
    assert svc.clear_session_coordinates("anon-sid")["cleared"]
    assert svc.get_session_coordinates("anon-sid") is None
    # 现有匿名模型没有独立可验证身份，不能声称区分两个持有同 sid 的匿名客户端。
    svc.set_session_coordinates("anon-sid", COORDS)
    conv, _ = store._ANON_SESSIONS["anon-sid"]
    store._ANON_SESSIONS["anon-sid"] = (conv, time.time() - store.ANON_TTL - 1)
    for operation in (lambda: svc.get_session_coordinates("anon-sid"),
                      lambda: svc.set_session_coordinates("anon-sid", OTHER),
                      lambda: svc.clear_session_coordinates("anon-sid")):
        with pytest.raises(svc.SessionLocationAccessDenied):
            operation()


def test_routes_signed_identity_and_uniform_denial(locations):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.routers.weather import router
    from app.services.auth import make_token

    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        def identity(uid):
            client.cookies.clear()
            if uid:
                client.cookies.set("wtt_auth", make_token(uid))

        identity("alice")
        assert client.post("/api/weather/coordinates", json={
            "session_id": "alice-sid", "coordinates": COORDS,
        }).status_code == 200
        before = locations.get_session_coordinates("alice-sid", "alice")
        denied = []
        for uid in ("bob", None):
            identity(uid)
            for sid in ("alice-sid", "unknown"):
                for response in (
                    client.post("/api/weather/coordinates", json={"session_id": sid, "coordinates": OTHER}),
                    client.get("/api/weather/coordinates", params={"session_id": sid}),
                    client.post("/api/weather/coordinates", json={"session_id": sid}),
                    client.get("/api/weather", params={"session_id": sid}),
                ):
                    assert response.status_code == 403
                    denied.append(response.json())
                assert locations.get_session_coordinates("alice-sid", "alice") == before
        assert all(item == {"detail": "无法访问会话坐标"} for item in denied)
        identity("alice")
        assert client.get("/api/weather/coordinates", params={"session_id": "alice-sid"}).json()["coordinates"] == COORDS
        assert client.get("/api/weather", params={"session_id": "alice-sid"}).status_code == 200
        assert client.post("/api/weather/coordinates", json={"session_id": "alice-sid"}).json()["cleared"]
        for _ in range(2):
            assert client.get("/api/weather/coordinates", params={"session_id": "alice-sid"}).json()["coordinates"] is None
        # 无 sid 的城市兜底不再把 IP 伪造成会话身份。
        identity(None)
        assert client.get("/api/weather", params={"city": "北京"}).status_code == 200
        assert client.post("/api/weather/coordinates", json={"session_id": "anon-sid", "coordinates": OTHER}).status_code == 200
        assert client.get("/api/weather/coordinates", params={"session_id": "anon-sid"}).json()["coordinates"] == OTHER
        assert client.post("/api/weather/coordinates", json={"session_id": "anon-sid"}).json()["cleared"]
