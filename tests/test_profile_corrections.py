"""会话画像确定性纠正服务 —— 005 T010/T011

覆盖 contracts K2/K3/K5/K6、data-model §1/§3：

  - `EDITABLE_FIELDS = PROFILE_FIELDS − {summary}` 且非 `_`/非策略评估域；
    `*_remove` 只能由服务端从 `remove_value` op 内部生成。
  - op `replace|add|remove_value|clear` 与形态匹配；
    列表 `remove_value` 经 `{"<field>_remove": [...]}` 走既有 `_merge_profile`；
    标量 `clear` 在合并结果上显式 `pop(field)`（绝不改 `_merge_profile`）。
  - 值校验/归一：`primary ∈ MOTIVATIONS`、`hours`（`_norm_hours` 1–12）、
    `primary_intensity` 1–5、有界字符串与列表项；非法给明确可读错误。
  - 批次原子性：先全量校验，任一非法整批零写入、不返回部分 `applied`。
  - 返回 CorrectionResult 字段；不追加 messages/tool_calls、零 LLM。

零真实 LLM、零网络、零真实 `data/wtt.db`。
"""
import json

import pytest

from app.services.conversation import corrections as corr
from app.services.conversation.models import Conversation
from wtt_core.profile import PROFILE_FIELDS


def _conv(profile=None, turn=4):
    return Conversation(
        session_id="ses_corr_1",
        profile=profile if profile is not None else {
            "destination": "西安",
            "primary": "美食/感官",
            "hours": 8,
            "companions": "父母",
            "must_see": ["大熊猫基地", "宽窄巷子"],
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


# ── 白名单 ──

def test_editable_fields_whitelist():
    """白名单 = PROFILE_FIELDS − {summary}，不含内部/策略域。"""
    assert corr.EDITABLE_FIELDS == set(PROFILE_FIELDS) - {"summary"}
    for banned in ("summary", "_turns", "_delegated_to", "guidance",
                   "strategy_mode", "persona", "ground_truth", "api_key",
                   "must_see_remove"):
        assert banned not in corr.EDITABLE_FIELDS


@pytest.mark.parametrize("field", [
    "summary", "_turns", "_delegated_to", "guidance", "guidance_mode",
    "strategy_mode", "strategy_version", "persona", "ground_truth",
    "api_key", "secret_key", "must_see_remove", "unknown_field",
])
def test_forbidden_fields_rejected(field):
    """内部/策略/派生/直写 *_remove 字段一律拒绝。"""
    conv = _conv()
    before = dict(conv.profile)
    with pytest.raises(corr.CorrectionError) as ei:
        _apply(conv, [{"field": field, "op": "replace", "value": "x"}])
    assert ei.value.errors
    assert conv.profile == before


# ── replace ──

def test_replace_scalar_overwrites_old_value():
    """标量替换：新值覆盖旧值，旧值失效。"""
    conv = _conv()
    res = _apply(conv, [
        {"field": "destination", "op": "replace", "value": "成都"},
        {"field": "companions", "op": "replace", "value": "朋友"},
    ])
    assert conv.profile["destination"] == "成都"
    assert conv.profile["companions"] == "朋友"
    assert res["applied"] == [
        {"field": "destination", "op": "replace", "ok": True},
        {"field": "companions", "op": "replace", "ok": True},
    ]


def test_replace_normalized_fields():
    """primary / hours / primary_intensity 归一与校验。"""
    conv = _conv()
    _apply(conv, [
        {"field": "primary", "op": "replace", "value": "文化/沉浸"},
        {"field": "hours", "op": "replace", "value": "半天"},
        {"field": "primary_intensity", "op": "replace", "value": "4"},
    ])
    assert conv.profile["primary"] == "文化/沉浸"
    assert conv.profile["hours"] == 4
    assert conv.profile["primary_intensity"] == 4


def test_replace_whole_list():
    """replace 整列表替换。"""
    conv = _conv()
    _apply(conv, [{"field": "must_see", "op": "replace",
                   "value": ["武侯祠", "杜甫草堂"]}])
    assert conv.profile["must_see"] == ["武侯祠", "杜甫草堂"]


# ── add / remove_value ──

def test_add_list_dedupes_and_keeps_existing():
    """add 列表去重累加，不丢已有值。"""
    conv = _conv()
    _apply(conv, [{"field": "interests", "op": "add",
                   "values": ["古建筑", "咖啡馆", "古建筑"]}])
    assert conv.profile["interests"] == ["咖啡馆", "古建筑"]


def test_remove_value_single_item_does_not_harm_others():
    """列表单值删经 `<field>_remove` 走 _merge_profile，不误伤同字段其他值。"""
    conv = _conv()
    _apply(conv, [{"field": "must_see", "op": "remove_value",
                   "value": "宽窄巷子"}])
    assert conv.profile["must_see"] == ["大熊猫基地"]
    assert conv.profile["interests"] == ["咖啡馆"]


def test_remove_value_batch_values():
    """remove_value 支持批量删值。"""
    conv = _conv()
    _apply(conv, [{"field": "must_see", "op": "remove_value",
                   "values": ["大熊猫基地", "宽窄巷子"]}])
    assert conv.profile["must_see"] == []


def test_remove_value_generated_key_uses_merge_profile():
    """`_remove` 键只能由服务端内部生成并走既有 `_merge_profile`。"""
    from app.services.conversation.profile import _merge_profile

    merge, clears, applied = corr.validate_corrections(
        [{"field": "must_see", "op": "remove_value", "value": "宽窄巷子"}])
    assert "must_see_remove" in merge
    assert merge["must_see_remove"] == ["宽窄巷子"]
    assert clears == []
    assert _merge_profile({"must_see": ["大熊猫基地", "宽窄巷子"]},
                          merge)["must_see"] == ["大熊猫基地"]
    assert applied == [{"field": "must_see", "op": "remove_value", "ok": True}]


def test_remove_then_add_in_same_batch():
    """同批先删后加：旧值删掉、新值加入。"""
    conv = _conv()
    _apply(conv, [
        {"field": "must_see", "op": "remove_value", "value": "宽窄巷子"},
        {"field": "must_see", "op": "add", "values": ["杜甫草堂"]},
    ])
    assert conv.profile["must_see"] == ["大熊猫基地", "杜甫草堂"]


# ── clear ──

def test_clear_scalar_pops_field():
    """标量 clear 在合并结果上显式 pop，后续 ready/guidance 读不到旧值。"""
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "clear"}])
    assert "destination" not in conv.profile


def test_clear_primary_makes_ready_false():
    """清空主动机 → _is_ready 转 False，conv.ready 同步更新。"""
    conv = _conv()
    assert conv.ready is True
    _apply(conv, [{"field": "primary", "op": "clear"}])
    assert "primary" not in conv.profile
    assert conv.ready is False


def test_clear_multiple_scalars_and_list():
    """批量 clear：标量 pop + 列表整组撤回。"""
    conv = _conv()
    _apply(conv, [
        {"field": "hours", "op": "clear"},
        {"field": "companions", "op": "clear"},
        {"field": "must_see", "op": "clear"},
    ])
    for field in ("hours", "companions", "must_see"):
        assert field not in conv.profile


def test_merge_profile_semantics_unchanged_on_empty_values():
    """既有 `_merge_profile` 对空值仍跳过（服务层 pop 未污染共享语义）。"""
    from app.services.conversation.profile import _merge_profile

    out = _merge_profile({"destination": "西安", "must_see": ["A"]},
                         {"destination": "", "must_see": []})
    assert out == {"destination": "西安", "must_see": ["A"]}


# ── 值校验 ──

@pytest.mark.parametrize("value", ["随便逛逛", "未知", "", 123, ["美食/感官"]])
def test_invalid_primary_rejected(value):
    """非七类动机 / 占位词 / 非字符串 → 可读错误，零写入。"""
    conv = _conv()
    before = dict(conv.profile)
    with pytest.raises(corr.CorrectionError) as ei:
        _apply(conv, [{"field": "primary", "op": "replace", "value": value}])
    assert ei.value.errors and "primary" in str(ei.value.detail)
    assert conv.profile == before


@pytest.mark.parametrize("value", [0, 13, -1, "abc", "未知", 99.5, [8]])
def test_invalid_hours_rejected(value):
    """hours 必须经 _norm_hours 归一为 1–12 整数。"""
    conv = _conv()
    with pytest.raises(corr.CorrectionError):
        _apply(conv, [{"field": "hours", "op": "replace", "value": value}])
    assert conv.profile["hours"] == 8


@pytest.mark.parametrize("value", [0, 6, -1, "abc", 3.5, [3]])
def test_invalid_intensity_rejected(value):
    """primary_intensity 必须 1–5。"""
    conv = _conv()
    with pytest.raises(corr.CorrectionError):
        _apply(conv, [{"field": "primary_intensity", "op": "replace",
                       "value": value}])
    assert "primary_intensity" not in conv.profile


@pytest.mark.parametrize("field", ["destination", "origin", "companions", "pace"])
@pytest.mark.parametrize("value", ["", "未知", "都行", ["成都"], 123, "x" * 61])
def test_invalid_scalar_string_rejected(field, value):
    """标量字符串：清洗后非空、有界长度、非占位词。"""
    conv = _conv()
    with pytest.raises(corr.CorrectionError):
        _apply(conv, [{"field": field, "op": "replace", "value": value}])


def test_destination_accepts_any_bounded_city_string():
    """城市不在画像写入新造硬白名单（数据边界仍在下游）。"""
    conv = _conv()
    _apply(conv, [{"field": "destination", "op": "replace", "value": "某未接入小城"}])
    assert conv.profile["destination"] == "某未接入小城"


@pytest.mark.parametrize("op", ["replace", "add", "remove_value"])
@pytest.mark.parametrize("value", ["单值", ["A", ""], ["未知"], ["x" * 61], []])
def test_invalid_list_value_rejected(op, value):
    """列表字段形态/有界项校验。"""
    conv = _conv()
    kwargs = {"values": value} if op != "replace" else {"value": value}
    with pytest.raises(corr.CorrectionError):
        _apply(conv, [{"field": "must_see", "op": op, **kwargs}])


# ── 形态/op 匹配 ──

@pytest.mark.parametrize("op", ["add", "remove_value"])
def test_add_and_remove_only_for_list_fields(op):
    """add/remove_value 仅用于 LIST_FIELDS。"""
    conv = _conv()
    with pytest.raises(corr.CorrectionError):
        _apply(conv, [{"field": "destination", "op": op, "value": "成都"}])


def test_replace_scalar_with_list_rejected():
    """标量字段不接受列表。"""
    conv = _conv()
    with pytest.raises(corr.CorrectionError):
        _apply(conv, [{"field": "destination", "op": "replace",
                       "value": ["成都"]}])


def test_unknown_op_rejected():
    """未知 op 拒绝。"""
    conv = _conv()
    with pytest.raises(corr.CorrectionError):
        _apply(conv, [{"field": "destination", "op": "delete"}])


def test_clear_with_value_rejected():
    """clear 不接受值。"""
    conv = _conv()
    with pytest.raises(corr.CorrectionError):
        _apply(conv, [{"field": "destination", "op": "clear", "value": "成都"}])


def test_empty_or_malformed_batch_rejected():
    """空批次 / 非列表 corrections / 非 dict op 拒绝。"""
    conv = _conv()
    for batch in ({"corrections": []}, {"corrections": "bad"},
                  [{"corrections": "bad"}], []):
        with pytest.raises(corr.CorrectionError):
            corr.apply_profile_corrections(conv, batch)


# ── 批次原子性 ──

def test_invalid_op_in_batch_writes_nothing():
    """任一 op 非法 → 整批零写入、不返回部分 applied。"""
    conv = _conv()
    snapshot = dict(conv.profile)
    with pytest.raises(corr.CorrectionError) as ei:
        _apply(conv, [
            {"field": "destination", "op": "replace", "value": "成都"},
            {"field": "hours", "op": "replace", "value": 99},
            {"field": "must_see", "op": "remove_value", "value": "宽窄巷子"},
        ])
    assert conv.profile == snapshot
    assert len(ei.value.errors) >= 1


# ── 结果形状 ──

def test_result_shape_and_no_side_effects():
    """CorrectionResult 字段齐全；不追加 messages/tool_calls；known_info 一致。"""
    from app.services.conversation import build_known_info_view

    conv = _conv()
    msgs_before = list(conv.messages)
    res = _apply(conv, [{"field": "destination", "op": "replace",
                         "value": "成都"}])
    assert set(res) == {"ok", "session_id", "profile", "summary", "ready",
                        "turn", "known_info", "applied"}
    assert res["ok"] is True
    assert res["session_id"] == conv.session_id
    assert res["turn"] == conv.turn
    assert res["summary"]
    assert "_turns" not in res["profile"]
    assert res["known_info"] == build_known_info_view(conv.profile, conv.turn,
                                                       conv.ready)
    assert conv.messages == msgs_before
    assert conv.tool_calls == []


# ── 阻塞 1：非字符串 op / 非 hashable field / NaN·Inf 不得抛未捕获异常 ──

@pytest.mark.parametrize("bad_op", [[], {}, 123, None, True, float("nan"),
                                     float("inf")])
def test_non_string_op_rejected_with_correction_error(bad_op):
    """op 为 list/dict/int/None/bool/NaN → CorrectionError（非 TypeError）。"""
    conv = _conv()
    before = dict(conv.profile)
    with pytest.raises(corr.CorrectionError) as ei:
        _apply(conv, [{"field": "destination", "op": bad_op, "value": "成都"}])
    assert ei.value.status_code == 422
    assert ei.value.detail
    assert conv.profile == before


@pytest.mark.parametrize("bad_field", [[], {}, 123, None, True])
def test_non_string_or_unhashable_field_rejected(bad_field):
    """field 为 list/dict/int/None/bool → CorrectionError，零写入。"""
    conv = _conv()
    before = dict(conv.profile)
    with pytest.raises(corr.CorrectionError) as ei:
        _apply(conv, [{"field": bad_field, "op": "replace", "value": "成都"}])
    assert ei.value.status_code == 422
    assert conv.profile == before


@pytest.mark.parametrize("bad_hours", [float("nan"), float("inf"),
                                        float("-inf"), 10 ** 400])
def test_nan_inf_hours_rejected_with_correction_error(bad_hours):
    """hours 传 NaN / ±Inf → CorrectionError（不得 ValueError/OverflowError）。"""
    conv = _conv()
    before = dict(conv.profile)
    with pytest.raises(corr.CorrectionError) as ei:
        _apply(conv, [{"field": "hours", "op": "replace", "value": bad_hours}])
    assert ei.value.status_code == 422
    assert conv.profile == before


@pytest.mark.parametrize("bad_int", [float("nan"), float("inf"), float("-inf")])
def test_nan_inf_intensity_rejected_with_correction_error(bad_int):
    """primary_intensity 传 NaN / ±Inf → CorrectionError。"""
    conv = _conv()
    before = dict(conv.profile)
    with pytest.raises(corr.CorrectionError) as ei:
        _apply(conv, [{"field": "primary_intensity", "op": "replace",
                       "value": bad_int}])
    assert ei.value.status_code == 422
    assert conv.profile == before


@pytest.mark.parametrize("bad_value", [{"a": 1}, ["成都"], {1, 2}, b"cd"])
def test_unexpected_value_types_rejected(bad_value):
    """value 传 dict/list/set/bytes 异常形态 → CorrectionError，不抛 TypeError。"""
    conv = _conv()
    before = dict(conv.profile)
    with pytest.raises(corr.CorrectionError) as ei:
        _apply(conv, [{"field": "destination", "op": "replace",
                       "value": bad_value}])
    assert ei.value.status_code == 422
    assert conv.profile == before


# ── 阻塞 2：派生 summary 失效清理，客户端仍不能写 summary ──

def test_derived_summary_invalidated_after_correction():
    """纠正成功合并后 pop 旧 profile['summary']；top summary/groups 不含旧文本。"""
    from app.services.conversation import build_known_info_view

    old_summary = "想去西安，和父母一起逛宽窄巷子"
    conv = _conv(profile={
        "destination": "西安", "primary": "美食/感官", "hours": 8,
        "companions": "父母", "must_see": ["宽窄巷子"],
        "summary": old_summary, "_turns": 4,
    })
    res = _apply(conv, [
        {"field": "destination", "op": "replace", "value": "成都"},
        {"field": "companions", "op": "replace", "value": "朋友"},
        {"field": "must_see", "op": "remove_value", "value": "宽窄巷子"},
    ])
    # 画像与响应里都不再残留旧派生文本
    assert "summary" not in conv.profile
    assert "summary" not in res["profile"]
    assert res["summary"] and "一句话概括" not in res["summary"]
    # known_info 各分组 value 不含旧词；summary 分组不再展示旧概括
    groups = res["known_info"]["groups"]
    assert all(g["field"] != "summary" for g in groups)
    for g in groups:
        vals = g["value"] if isinstance(g["value"], list) else [g["value"]]
        for v in vals:
            assert v != old_summary
            for old in ("西安", "父母", "宽窄巷子"):
                assert old not in str(v)
    for surface in (json.dumps(res["profile"], ensure_ascii=False),
                    json.dumps(res["known_info"], ensure_ascii=False),
                    res["summary"]):
        for old in ("西安", "父母", "宽窄巷子"):
            assert old not in surface, old


def test_clear_only_still_invalidates_derived_summary():
    """仅 clear 字段（无新值合并）也清理旧派生 summary。"""
    conv = _conv(profile={"destination": "西安",
                          "summary": "西安 · 和父母一起"})
    _apply(conv, [{"field": "destination", "op": "clear"}])
    assert "summary" not in conv.profile


@pytest.mark.parametrize("op", ["replace", "add", "remove_value", "clear"])
def test_client_still_cannot_write_summary(op):
    """客户端直写 summary 仍拒绝（不在 EDITABLE_FIELDS）。"""
    conv = _conv(profile={"destination": "成都",
                          "summary": "一句话概括：成都"})
    before = dict(conv.profile)
    with pytest.raises(corr.CorrectionError) as ei:
        _apply(conv, [{"field": "summary", "op": op, "value": "伪造概括"}])
    assert ei.value.status_code == 422
    assert conv.profile == before


# ── T-G4-02D：primary 确认锁（内部 `_confirmed_primary` 锚点） ──

_A_MOTIVE = "探索/新奇"
_B_MOTIVE = "文化/沉浸"
_C_MOTIVE = "恢复/逃离"


class _ExtractFakeLLM:
    """零网络假模型：只让抽取返回指定 primary，回复固定一句话。"""

    def __init__(self, extracted):
        self.extracted = extracted
        self.extract_calls = 0

    def json_chat(self, messages, temperature=0.0):
        self.extract_calls += 1
        return dict(self.extracted)

    def chat_raw(self, *a, **kw):
        class _Msg:
            content = "好的，我们继续聊。"
            tool_calls = None
        return _Msg()


def _chat_with_extract(monkeypatch, session_id, extracted):
    """跑一轮真实编排合并链路（假模型、匿名内存会话），断言存储值并清理会话。"""
    from app.services import web_search as web_search_svc
    from app.services.conversation import store as convo_store
    import app.services.conversation.orchestrator as orch

    monkeypatch.setattr(web_search_svc, "can_use_search", lambda: False)
    # 隔离本地城市库查询（不在单测里触发 data/wtt.db 连接）
    monkeypatch.setattr(orch, "_is_supported_destination", lambda d: True)
    fake = _ExtractFakeLLM(extracted)
    try:
        out = orch.chat(session_id, "继续随便聊聊", llm=fake,
                        strategy_mode="baseline")
        # 跨请求视角：重新 load_session 取回后端保存的画像
        stored = convo_store.load_session(out.session_id)
        return out, stored, fake
    finally:
        convo_store._ANON_SESSIONS.pop(out.session_id if "out" in locals()
                                       else session_id, None)


def test_primary_confirm_lock_prevents_model_override_and_persists(monkeypatch):
    """判据 A：确认 A 后模型抽取不同合法 B，后端存储仍为 A，且不污染公开 profile。"""
    from app.services.conversation import store as convo_store
    from app.services.conversation.profile import (
        CONFIRMED_PRIMARY_KEY, _merge_profile,
    )
    from wtt_core.profile import public_profile

    conv = _conv()
    res = _apply(conv, [{"field": "primary", "op": "replace", "value": _A_MOTIVE}])
    assert conv.profile["primary"] == _A_MOTIVE
    assert conv.profile[CONFIRMED_PRIMARY_KEY] == _A_MOTIVE
    # 对外响应 / public_profile / summary 均不暴露内部锚点键
    assert CONFIRMED_PRIMARY_KEY not in res["profile"]
    assert CONFIRMED_PRIMARY_KEY not in public_profile(conv.profile)
    assert all(not k.startswith("_") for k in res["profile"])
    # 模拟登录会话 profile JSON 序列化往返（store 落库同构），锚点随 profile 持久
    reloaded = json.loads(json.dumps(conv.profile, ensure_ascii=False))
    assert _merge_profile(reloaded, {"primary": _B_MOTIVE})["primary"] == _A_MOTIVE

    # 跨请求聊天编排：抽取返回 B，匿名存储保存后重新 load_session 仍为 A
    sid = "ses_lock_a"
    conv.session_id = sid
    convo_store.save_session(conv, user_id=None)
    out, stored, fake = _chat_with_extract(
        monkeypatch, sid, {"primary": _B_MOTIVE})
    assert fake.extract_calls == 1
    assert out.profile["primary"] == _A_MOTIVE
    assert stored.profile["primary"] == _A_MOTIVE
    assert stored.profile[CONFIRMED_PRIMARY_KEY] == _A_MOTIVE


def test_primary_confirm_lock_reconfirm_and_clear(monkeypatch):
    """判据 B：再次确认 C 更新锚点并防 B；clear 清锚点后模型可写入新动机。"""
    from app.services.conversation import store as convo_store
    from app.services.conversation.profile import CONFIRMED_PRIMARY_KEY

    conv = _conv()
    _apply(conv, [{"field": "primary", "op": "replace", "value": _A_MOTIVE}])
    res = _apply(conv, [{"field": "primary", "op": "replace", "value": _C_MOTIVE}])
    assert res["profile"]["primary"] == _C_MOTIVE
    assert conv.profile[CONFIRMED_PRIMARY_KEY] == _C_MOTIVE

    sid = "ses_lock_b"
    conv.session_id = sid
    convo_store.save_session(conv, user_id=None)
    _, stored_c, _ = _chat_with_extract(
        monkeypatch, sid, {"primary": _B_MOTIVE})
    assert stored_c.profile["primary"] == _C_MOTIVE
    assert stored_c.profile[CONFIRMED_PRIMARY_KEY] == _C_MOTIVE

    _apply(conv, [{"field": "primary", "op": "clear"}])
    assert "primary" not in conv.profile
    assert CONFIRMED_PRIMARY_KEY not in conv.profile
    convo_store.save_session(conv, user_id=None)
    _, stored_after_clear, _ = _chat_with_extract(
        monkeypatch, sid, {"primary": _B_MOTIVE})
    assert stored_after_clear.profile["primary"] == _B_MOTIVE
    assert CONFIRMED_PRIMARY_KEY not in stored_after_clear.profile


def test_primary_confirm_lock_session_isolation_and_reset(monkeypatch):
    """判据 C：新开会话 / 不存在 session_id 重开不继承旧会话确认锁。"""
    from app.services.conversation import store as convo_store

    conv = _conv()
    _apply(conv, [{"field": "primary", "op": "replace", "value": _A_MOTIVE}])
    sid = "ses_lock_c_old"
    conv.session_id = sid
    convo_store.save_session(conv, user_id=None)
    try:
        # 新 session_id 不存在 → 新建会话，模型抽取 B 正常写入
        new_conv, stored_new, _ = _chat_with_extract(
            monkeypatch, "ses_lock_c_new", {"primary": _B_MOTIVE})
        assert new_conv.session_id and new_conv.session_id != sid
        assert stored_new.profile["primary"] == _B_MOTIVE
        # 原会话锁仍在
        assert convo_store.load_session(sid).profile["primary"] == _A_MOTIVE
    finally:
        convo_store._ANON_SESSIONS.pop(sid, None)


def test_primary_unconfirmed_keeps_original_merge_and_chat_behavior(monkeypatch):
    """判据 D：未确认过 primary 时 `_merge_profile` 默认签名与聊天抽取覆盖不变。"""
    from app.services.conversation import store as convo_store
    from app.services.conversation.profile import (
        CONFIRMED_PRIMARY_KEY, _merge_profile,
    )

    assert _merge_profile({"primary": _A_MOTIVE}, {"primary": _B_MOTIVE}) == {
        "primary": _B_MOTIVE,
    }
    conv = _conv()
    assert CONFIRMED_PRIMARY_KEY not in conv.profile
    sid = "ses_lock_d_unconfirmed"
    conv.session_id = sid
    convo_store.save_session(conv, user_id=None)
    _, stored, _ = _chat_with_extract(
        monkeypatch, sid, {"primary": _B_MOTIVE})
    assert stored.profile["primary"] == _B_MOTIVE
    assert CONFIRMED_PRIMARY_KEY not in stored.profile
