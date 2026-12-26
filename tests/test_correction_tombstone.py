"""会话内失效值墓碑 —— FIX-B1（方案 B 第 1 包）

覆盖 `conv.profile["_void"]` 的写入、旧会话兼容、去重与公开形状隔离：
  - `replace` / `clear` / `remove_value` 三类墓碑记 `(field, op, old_value, turn)`；
  - 批次校验失败（整批零写入）时不写墓碑；
  - 旧会话 JSON 缺 `_void` 时按默认空墓碑兼容，store 序列化结构不变；
  - `public_profile` / `known_info` / 顶层 `summary` / 公开 API 形状不含 `_void`；
  - 重复纠正墓碑合并去重；不改 `_merge_profile` 语义。

零真实 LLM、零网络、零真实 `data/wtt.db`。
"""
import json
import sqlite3

import pytest

from app.core import db as db_module
from app.services.conversation import corrections as corr
from app.services.conversation import store as convo_store
from app.services.conversation.known_info import build_known_info_view
from app.services.conversation.models import VOID_KEY, Conversation
from app.services.conversation.profile import _merge_profile
from wtt_core.profile import profile_summary, public_profile


def _conv(profile=None, turn=4):
    return Conversation(
        session_id="ses_void_1",
        profile=profile if profile is not None else {
            "destination": "西安",
            "primary": "美食/感官",
            "hours": 8,
            "companions": "父母",
            "must_see": ["宽窄巷子", "大熊猫基地"],
            "interests": ["咖啡馆"],
            "_turns": 4,
            "_delegated_to": {"name": "平台助手"},
        },
        messages=[{"role": "user", "content": "想去西安"}],
        turn=turn,
        ready=True,
    )


def _apply(conv, ops):
    return corr.apply_profile_corrections(conv, {"corrections": ops})


def _void(conv):
    """读解码后的墓碑条目（供 B2 守卫使用）。"""
    return corr.void_entries(conv.profile)


def _raw_void(conv):
    return conv.profile.get(VOID_KEY)


# ── 墓碑结构与三类写入 ──

def test_replace_scalar_records_old_value_and_turn():
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    entries = _void(conv)
    assert entries == [{"field": "destination", "op": "replace",
                        "old_value": "西安", "turn": 4}]
    assert set(entries[0]) == {"field", "op", "old_value", "turn"}


def test_replace_scalar_same_value_writes_no_tombstone():
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "replace", "value": "西安"}])
    assert _void(conv) == []


def test_replace_list_records_whole_old_list():
    conv = _conv()
    _apply(conv, [{"field": "must_see", "op": "replace",
                   "value": ["武侯祠", "杜甫草堂"]}])
    assert _void(conv) == [{"field": "must_see", "op": "replace",
                            "old_value": ["宽窄巷子", "大熊猫基地"], "turn": 4}]


def test_clear_scalar_records_whole_old_value():
    conv = _conv()
    _apply(conv, [{"field": "hours", "op": "clear"}])
    assert _void(conv) == [{"field": "hours", "op": "clear",
                            "old_value": 8, "turn": 4}]


def test_clear_absent_field_records_clear_marker():
    conv = _conv(profile={"destination": "成都"})
    _apply(conv, [{"field": "hours", "op": "clear"}])
    assert _void(conv) == [{"field": "hours", "op": "clear",
                            "old_value": None, "turn": 4}]


def test_clear_list_records_old_list():
    conv = _conv()
    _apply(conv, [{"field": "must_see", "op": "clear"}])
    assert _void(conv) == [{"field": "must_see", "op": "clear",
                            "old_value": ["宽窄巷子", "大熊猫基地"], "turn": 4}]


def test_remove_value_single_records_deleted_item():
    conv = _conv()
    _apply(conv, [{"field": "must_see", "op": "remove_value",
                   "value": "宽窄巷子"}])
    assert _void(conv) == [{"field": "must_see", "op": "remove_value",
                            "old_value": "宽窄巷子", "turn": 4}]


def test_remove_value_batch_records_each_deleted_item():
    conv = _conv()
    _apply(conv, [{"field": "must_see", "op": "remove_value",
                   "values": ["宽窄巷子", "大熊猫基地"]}])
    assert _void(conv) == [
        {"field": "must_see", "op": "remove_value",
         "old_value": "宽窄巷子", "turn": 4},
        {"field": "must_see", "op": "remove_value",
         "old_value": "大熊猫基地", "turn": 4},
    ]


def test_remove_value_only_records_items_present_in_old_profile():
    conv = _conv()
    _apply(conv, [{"field": "must_see", "op": "remove_value",
                   "values": ["宽窄巷子", "不存在的景点"]}])
    assert [e["old_value"] for e in _void(conv)] == ["宽窄巷子"]


def test_multiple_corrections_in_batch_recorded_in_order():
    conv = _conv()
    _apply(conv, [
        {"field": "destination", "op": "replace", "value": "成都"},
        {"field": "companions", "op": "replace", "value": "朋友"},
        {"field": "hours", "op": "clear"},
        {"field": "must_see", "op": "remove_value", "value": "宽窄巷子"},
    ])
    assert [(e["field"], e["op"], e["old_value"]) for e in _void(conv)] == [
        ("destination", "replace", "西安"),
        ("companions", "replace", "父母"),
        ("hours", "clear", 8),
        ("must_see", "remove_value", "宽窄巷子"),
    ]
    assert all(e["turn"] == 4 for e in _void(conv))


# ── 去重与批次原子性 ──

def test_repeated_same_correction_dedups_tombstone():
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    conv.turn = 6
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    assert _void(conv) == [{"field": "destination", "op": "replace",
                            "old_value": "西安", "turn": 4}]


def test_cross_turn_abab_replace_dedups_existing_entry_and_keeps_first_turn():
    """A→B、B→A、A→B 跨次纠正：同 (field, op, old_value) 不重复追加，turn 保首轮。"""
    conv = _conv()  # destination=西安, turn=4
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    conv.turn = 5
    _apply(conv, [{"field": "destination", "op": "replace", "value": "西安"}])
    before = _void(conv)
    assert [(e["old_value"], e["turn"]) for e in before] == [
        ("西安", 4), ("成都", 5)]

    conv.turn = 6
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    after = _void(conv)
    assert len(after) == len(before) == 2
    assert after == before
    assert [(e["old_value"], e["turn"]) for e in after] == [
        ("西安", 4), ("成都", 5)]
    assert corr.void_entries(conv.profile) == after
    assert conv.profile["destination"] == "成都"


def test_repeated_clear_absent_field_dedups_null_marker():
    """对不存在的 hours 连续两次 clear：E(None)="null" 不得二次编码造成重复。"""
    conv = _conv(profile={"destination": "成都"})
    _apply(conv, [{"field": "hours", "op": "clear"}])
    before = _void(conv)
    assert before == [{"field": "hours", "op": "clear",
                       "old_value": None, "turn": 4}]
    assert _raw_void(conv)[0]["old_value"] == "null"

    conv.turn = 5
    _apply(conv, [{"field": "hours", "op": "clear"}])
    after = _void(conv)
    assert len(after) == 1
    assert after == before
    assert after[0]["turn"] == 4
    assert corr.void_entries(conv.profile) == after


def test_legacy_plaintext_void_entry_also_dedups():
    """外部/旧版明文墓碑条目参与归一化去重，不重复追加。"""
    conv = _conv(profile={"destination": "成都",
                          VOID_KEY: [{"field": "destination", "op": "replace",
                                      "old_value": "西安", "turn": 2}]})
    conv.turn = 6
    _apply(conv, [{"field": "destination", "op": "replace", "value": "西安"}])
    assert [(e["old_value"], e["turn"]) for e in _void(conv)] == [
        ("西安", 2), ("成都", 6)]


def test_non_json_serializable_old_value_does_not_leave_partial_write():
    """不可 JSON 序列化旧值不导致画像已改而墓碑写入抛错的半写状态。"""
    sentinel = object()
    conv = _conv(profile={"destination": sentinel, "hours": 8})
    before = dict(conv.profile)
    res = _apply(conv, [{"field": "destination", "op": "replace",
                         "value": "成都"}])
    assert conv.profile["destination"] == "成都"
    assert conv.profile["hours"] == before["hours"]
    assert _void(conv) == []
    assert res["ok"] is True


def test_replacing_back_records_new_old_value():
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    conv.turn = 7
    _apply(conv, [{"field": "destination", "op": "replace", "value": "西安"}])
    # 两次替换作废了不同旧值，各自记一条墓碑
    assert [(e["op"], e["old_value"], e["turn"]) for e in _void(conv)] == [
        ("replace", "西安", 4), ("replace", "成都", 7)]


def test_distinct_op_on_same_field_appends_distinct_entry():
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    conv.turn = 8
    _apply(conv, [{"field": "destination", "op": "clear"}])
    assert [(e["op"], e["old_value"]) for e in _void(conv)] == [
        ("replace", "西安"), ("clear", "成都")]


def test_batch_failure_writes_no_tombstone():
    conv = _conv()
    before = dict(conv.profile)
    with pytest.raises(corr.CorrectionError):
        _apply(conv, [
            {"field": "destination", "op": "replace", "value": "成都"},
            {"field": "hours", "op": "replace", "value": 99},
            {"field": "must_see", "op": "remove_value", "value": "宽窄巷子"},
        ])
    assert conv.profile == before
    assert VOID_KEY not in conv.profile


def test_batch_failure_does_not_mutate_existing_tombstones():
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    snapshot = _raw_void(conv)
    with pytest.raises(corr.CorrectionError):
        _apply(conv, [
            {"field": "hours", "op": "clear"},
            {"field": "primary", "op": "replace", "value": "随便逛逛"},
        ])
    assert _raw_void(conv) == snapshot
    assert _void(conv) == [{"field": "destination", "op": "replace",
                            "old_value": "西安", "turn": 4}]


def test_void_key_not_client_writable():
    for op in ("replace", "add", "remove_value", "clear"):
        conv = _conv()
        with pytest.raises(corr.CorrectionError):
            _apply(conv, [{"field": VOID_KEY, "op": op, "value": "伪造"}])
        assert VOID_KEY not in conv.profile
    assert VOID_KEY not in corr.EDITABLE_FIELDS


# ── 旧会话兼容与序列化结构 ──

def _insert_legacy_session(sid, profile, turn=3):
    payload = json.dumps({
        "profile": profile,
        "messages": [{"role": "user", "content": "想去西安"}],
        "turn": turn,
        "ready": True,
    }, ensure_ascii=False)
    with sqlite3.connect(db_module.DB_PATH) as conn:
        conn.execute(
            "INSERT INTO sessions (id,user_id,created_at,turn_count,profile,"
            "motivations,itinerary) VALUES (?,?,?,?,?,?,?)",
            (sid, "user_legacy", "2026-12-25T10:00:00", turn, payload, "{}",
             "{}"))


def test_legacy_session_without_void_loads_default_empty(tmp_db):
    _insert_legacy_session("ses_legacy_no_void", {"destination": "西安"})
    conv = convo_store.load_session("ses_legacy_no_void", user_id="user_legacy")
    assert conv is not None
    assert conv.profile["destination"] == "西安"
    assert conv.profile.get(VOID_KEY) == []
    assert _void(conv) == []


@pytest.mark.parametrize("void_value", [None, "bad", {}, 123])
def test_legacy_malformed_void_loads_default_empty(tmp_db, void_value):
    _insert_legacy_session("ses_legacy_bad_void",
                           {"destination": "西安", VOID_KEY: void_value})
    conv = convo_store.load_session("ses_legacy_bad_void",
                                     user_id="user_legacy")
    assert conv.profile.get(VOID_KEY) == []
    assert _void(conv) == []


def test_store_serialization_structure_unchanged(tmp_db):
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    convo_store.save_session(conv, user_id="user_void")
    with sqlite3.connect(db_module.DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT profile FROM sessions WHERE id=?", (conv.session_id,)
        ).fetchone()
    payload = json.loads(row["profile"])
    assert set(payload) == {"profile", "messages", "turn", "ready"}
    assert payload["profile"][VOID_KEY] == _raw_void(conv)
    loaded = convo_store.load_session(conv.session_id, user_id="user_void")
    assert _void(loaded) == [{"field": "destination", "op": "replace",
                              "old_value": "西安", "turn": 4}]


# ── 公开形状与最小暴露 ──

def test_public_profile_excludes_void():
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    assert VOID_KEY in conv.profile
    assert VOID_KEY not in public_profile(conv.profile)
    res = _apply(conv, [{"field": "hours", "op": "clear"}])
    assert VOID_KEY not in res["profile"]


def test_known_info_excludes_void():
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    view = build_known_info_view(conv.profile, conv.turn, conv.ready)
    assert VOID_KEY not in json.dumps(view, ensure_ascii=False)
    assert all(g["field"] != VOID_KEY for g in view["groups"])


def test_summary_and_result_summary_exclude_void():
    conv = _conv()
    res = _apply(conv, [{"field": "destination", "op": "replace",
                         "value": "成都"}])
    assert VOID_KEY not in profile_summary(conv.profile)
    assert VOID_KEY not in res["summary"]
    assert "西安" not in res["summary"]


def test_raw_profile_dump_does_not_contain_plaintext_old_values():
    """已作废旧值不以明文残留在原始 profile 序列化（含日志/DB motivations 列）。"""
    conv = _conv()
    _apply(conv, [
        {"field": "destination", "op": "replace", "value": "成都"},
        {"field": "companions", "op": "replace", "value": "朋友"},
        {"field": "must_see", "op": "remove_value", "value": "宽窄巷子"},
    ])
    blob = json.dumps(conv.profile, ensure_ascii=False)
    assert VOID_KEY in blob
    for old in ("西安", "父母", "宽窄巷子"):
        assert old not in blob


def test_to_dict_profile_keeps_internal_void():
    """to_dict()["profile"] 含 `_` 内部键属既有行为，不构成公开 API 泄露。"""
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    assert VOID_KEY in conv.to_dict()["profile"]
    assert set(conv.to_dict()) == {"session_id", "messages", "profile",
                                   "turn", "ready", "created_at"}


def test_void_entries_decodes_for_guard():
    """B2 守卫读取接口：返回解码后的 (field, op, old_value, turn) 条目。"""
    conv = _conv()
    _apply(conv, [
        {"field": "destination", "op": "replace", "value": "成都"},
        {"field": "must_see", "op": "remove_value", "value": "宽窄巷子"},
    ])
    decoded = corr.void_entries(conv.profile)
    assert decoded[0]["old_value"] == "西安"
    assert decoded[1]["old_value"] == "宽窄巷子"
    assert isinstance(_raw_void(conv), list)
    assert all(isinstance(e.get("old_value"), str) for e in _raw_void(conv))


def test_correction_result_shape_unchanged():
    conv = _conv()
    res = _apply(conv, [{"field": "destination", "op": "replace",
                         "value": "成都"}])
    assert set(res) == {"ok", "session_id", "profile", "summary", "ready",
                        "turn", "known_info", "applied"}
    assert res["applied"] == [{"field": "destination", "op": "replace",
                               "ok": True}]
    assert res["known_info"] == build_known_info_view(conv.profile, conv.turn,
                                                      conv.ready)


def test_apply_corrections_no_llm_no_messages_no_turn_change():
    conv = _conv()
    msgs = list(conv.messages)
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    assert conv.messages == msgs
    assert conv.tool_calls == []
    assert conv.turn == 4


def test_merge_profile_semantics_unchanged():
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "replace", "value": "成都"}])
    merged = _merge_profile({"destination": "成都", "must_see": ["大雁塔"]},
                            {"must_see": ["兵马俑"]})
    assert merged["must_see"] == ["大雁塔", "兵马俑"]
