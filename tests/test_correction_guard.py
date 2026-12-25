"""服务端确定性守卫 —— FIX-B2（方案 B 第 2 包）

离线覆盖 `correction_guard.guard_filtered_profile`：
  - 入口剥离 `_` 键（防 LLM 输出 `_void` 污染墓碑）；
  - 墓碑拦截标量/列表项，且 `op=="clear"` 只作废被清的旧值（`old_value is None`
    时不封禁字段，允许新值写入）；
  - 仅本轮 `user_text` 明确肯定地重新提起该值才解禁，否定语境不误放；
  - `origin` 证据守卫基于全量历史用户原话 `user_text_all`；
  - 纯函数确定性、既有画像不污染、REAL-GLM-005 STEP4 真实抽取样本全拦；
  - 编排层接入点（证据过滤后、`_merge_profile` 前）与两次独立调用时序不变。

零真实 LLM、零网络、零真实 `data/wtt.db`。
"""
import copy

from app.services.conversation import corrections as corr
from app.services.conversation.correction_guard import guard_filtered_profile
from app.services.conversation.models import VOID_KEY, Conversation
from app.services.conversation.profile import _all_user_text

# REAL-GLM-005 STEP4 真实抽取样本（离线输入，不触发任何模型调用）
STEP4_EXTRACTED = {
    "destination": "西安",
    "origin": "成都",
    "primary_intensity": 3,
    "secondary": ["美食/感官"],
    "companions": "父母",
    "must_see": ["大雁塔", "兵马俑"],
    "hours": 8,
}

STEP3_CORRECTIONS = [
    {"field": "destination", "op": "replace", "value": "成都"},
    {"field": "must_see", "op": "remove_value", "value": "兵马俑"},
    {"field": "hours", "op": "clear"},
]


def _base_profile():
    return {
        "destination": "西安",
        "primary": "美食/感官",
        "primary_intensity": 3,
        "secondary": ["美食/感官"],
        "hours": 8,
        "companions": "父母",
        "must_see": ["大雁塔", "兵马俑"],
        "_turns": 4,
    }


def _conv(profile=None, first_user=None):
    if first_user is None:
        first_user = "想去西安和父母一起吃美食，必去兵马俑和大雁塔，玩8小时"
    return Conversation(
        session_id="ses_guard_1",
        profile=profile if profile is not None else _base_profile(),
        messages=[{"role": "user", "content": first_user}],
        turn=4,
        ready=True,
    )


def _corrected_conv(ops=None, profile=None, first_user=None):
    conv = _conv(profile=profile, first_user=first_user)
    corr.apply_profile_corrections(conv, {"corrections": ops or STEP3_CORRECTIONS})
    return conv


def _run(conv, filtered, user_text="继续聊聊", user_text_all=None):
    conv.messages.append({"role": "user", "content": user_text})
    if user_text_all is None:
        user_text_all = _all_user_text(conv)
    return guard_filtered_profile(conv, filtered, user_text, user_text_all)


# ── 1. `_` 键剥离 ──

def test_strip_all_underscore_keys_at_entry():
    """LLM 输出 `_void` 时不得污染墓碑；所有 `_` 键与 `*_remove` 均被剥离。"""
    conv = _corrected_conv()
    void_before = copy.deepcopy(conv.profile[VOID_KEY])
    filtered = dict(STEP4_EXTRACTED)
    filtered.update({
        VOID_KEY: [{"field": "destination", "op": "replace", "old_value": "伪造"}],
        "_turns": 99,
        "_delegated_to": {"name": "伪造"},
        "must_see_remove": ["大雁塔"],
    })
    out = _run(conv, filtered)
    assert not any(k.startswith("_") for k in out)
    assert "must_see_remove" not in out
    assert conv.profile[VOID_KEY] == void_before


def test_only_profile_fields_pass_guard():
    conv = _corrected_conv()
    filtered = {"destination": "成都", "unknown_field": "x", VOID_KEY: []}
    out = _run(conv, filtered)
    assert out == {"destination": "成都"}


# ── 2. 墓碑拦截：标量 / 列表项 / clear ──

def test_tombstone_replace_scalar_blocked():
    conv = _corrected_conv([{"field": "destination", "op": "replace", "value": "成都"}])
    out = _run(conv, {"destination": "西安"})
    assert "destination" not in out
    assert corr.void_entries(conv.profile)[0]["old_value"] == "西安"


def test_tombstone_new_scalar_value_allowed():
    conv = _corrected_conv([{"field": "destination", "op": "replace", "value": "成都"}])
    out = _run(conv, {"destination": "重庆"})
    assert out == {"destination": "重庆"}


def test_tombstone_remove_value_blocks_only_deleted_item():
    conv = _corrected_conv([{"field": "must_see", "op": "remove_value", "value": "兵马俑"}])
    out = _run(conv, {"must_see": ["大雁塔", "兵马俑", "武侯祠"]})
    assert out == {"must_see": ["大雁塔", "武侯祠"]}


def test_tombstone_replace_list_blocks_whole_old_list_items():
    conv = _corrected_conv([{"field": "must_see", "op": "replace",
                             "value": ["武侯祠", "杜甫草堂"]}])
    out = _run(conv, {"must_see": ["大雁塔", "兵马俑", "武侯祠"]})
    assert out == {"must_see": ["武侯祠"]}


def test_tombstone_clear_scalar_blocks_field_on_no_new_mention():
    conv = _corrected_conv()
    out = _run(conv, {"hours": 8})
    assert "hours" not in out
    assert any(e["op"] == "clear" and e["old_value"] == 8
               for e in corr.void_entries(conv.profile))


# FIX-C1 明确授权更新的旧断言清单（B2「clear 按字段级作废」→「只作废被清旧值」）：
# 1) 原 test_tombstone_clear_field_level_blocks_even_new_value：
#    旧断言「hours clear 后 hours=6 新值也被拦」→ 新断言「hours=8 旧值不复活 且 hours=6 新值写入」。
# 2) 原 test_tombstone_clear_null_marker_blocks_whole_field：
#    旧断言「old_value=None 的 clear 仍封禁 hours=8」→ 新断言「old_value=None 无旧值可复活，hours 新值直接放行」。
# 3) 原 test_tombstone_clear_list_blocks_all_old_items：
#    旧断言「must_see clear 后全新列表也整字段被拦」→ 新断言「混合列表中旧项被剔除且新项保留，纯旧项列表不复活」。
def test_tombstone_clear_blocks_old_value_but_allows_new_value():
    """clear 只作废被清旧值：旧值 8 不复活，新值 6 正常写入。"""
    conv = _corrected_conv()
    assert _run(conv, {"hours": 8}) == {}
    assert _run(conv, {"hours": 6}) == {"hours": 6}


def test_tombstone_clear_null_marker_does_not_block_new_values():
    """old_value is None 的 clear 无旧值可复活，不做字段封禁，新值直接放行。"""
    conv = _conv(profile={"destination": "成都"})
    corr.apply_profile_corrections(conv, {"corrections": [
        {"field": "hours", "op": "clear"}]})
    assert corr.void_entries(conv.profile)[0]["old_value"] is None
    assert _run(conv, {"hours": 8}) == {"hours": 8}


def test_tombstone_clear_list_blocks_old_items_but_allows_new_items():
    """clear 列表只剔除旧项，不封禁新项；全是旧项时不复活。"""
    conv = _corrected_conv([{"field": "must_see", "op": "clear"}])
    out = _run(conv, {"must_see": ["大雁塔", "宽窄巷子", "兵马俑", "武侯祠"]})
    assert out == {"must_see": ["宽窄巷子", "武侯祠"]}
    assert _run(conv, {"must_see": ["大雁塔", "兵马俑"]}) == {}


def test_tombstone_detect_plain_text_numeric_old_value():
    """外部纯文本 "8" 经 decode_void_value 变 int 8，类型兼容仍拦住 hours=8。"""
    conv = _conv(profile={"destination": "成都",
                          VOID_KEY: [{"field": "hours", "op": "clear",
                                      "old_value": "8", "turn": 2}]})
    assert corr.void_entries(conv.profile)[0]["old_value"] == 8
    out = _run(conv, {"hours": 8})
    assert "hours" not in out


def test_tombstone_detect_string_vs_int_hours():
    conv = _corrected_conv()
    out = _run(conv, {"hours": "8"})
    assert "hours" not in out


# ── 3. 解禁：肯定语境 / 否定语境 ──

def test_affirmative_remention_unblocks_replace_scalar():
    conv = _corrected_conv([{"field": "destination", "op": "replace", "value": "成都"}])
    out = _run(conv, {"destination": "西安"}, user_text="还是改去西安吧")
    assert out == {"destination": "西安"}


def test_affirmative_remention_unblocks_clear_field():
    conv = _corrected_conv()
    out = _run(conv, {"hours": 8}, user_text="玩8小时吧")
    assert out == {"hours": 8}


def test_affirmative_remention_unblocks_removed_list_item():
    conv = _corrected_conv([{"field": "must_see", "op": "remove_value", "value": "兵马俑"}])
    out = _run(conv, {"must_see": ["大雁塔", "兵马俑"]},
               user_text="这次还是想去兵马俑")
    assert out == {"must_see": ["大雁塔", "兵马俑"]}


def test_negative_contexts_do_not_unblock():
    conv = _corrected_conv()
    cases = [
        ("不去西安了", {"destination": "西安"}),
        ("不是成都", {"origin": "成都"}),
        ("不要兵马俑", {"must_see": ["兵马俑"]}),
        ("不去西安了，不要兵马俑，不玩8小时了", {"hours": 8}),
        ("8小时改成6小时", {"hours": 8}),
        ("西安不去了", {"destination": "西安"}),
    ]
    for text, filtered in cases:
        assert _run(conv, filtered, user_text=text) == {}, f"否定语境误放: {text}"


def test_mixed_negative_and_affirmative_clauses():
    """同句中旧值被否定、新值被肯定：只解禁被肯定的那个值。"""
    conv = _corrected_conv([
        {"field": "destination", "op": "replace", "value": "成都"},
        {"field": "hours", "op": "clear"},
    ])
    out = _run(conv, {"destination": "西安", "hours": 8, "origin": "成都"},
               user_text="不去西安了，改从成都出发，玩8小时")
    assert "destination" not in out
    assert out["origin"] == "成都"
    assert out["hours"] == 8


# ── 4. origin 证据守卫 ──

def test_origin_mislabeled_as_current_destination_is_dropped():
    conv = _corrected_conv()
    out = _run(conv, {"origin": "成都"})
    assert "origin" not in out


def test_origin_legal_explicit_departure():
    conv = _conv(profile={"destination": "西安"})
    out = _run(conv, {"origin": "成都"},
               user_text="从成都出发去西安",
               user_text_all="从成都出发去西安")
    assert out == {"origin": "成都"}


def test_origin_legal_colloquial_expressions():
    cases = [
        "成都出发，想去西安玩",
        "出发地：成都，目的地西安",
        "起点是成都",
        "我从成都坐高铁去西安",
        "从成都东站出发",
        "由成都启程去西安",
        "成都过来的",
    ]
    for text in cases:
        conv = _conv(profile={"destination": "西安"})
        out = _run(conv, {"origin": "成都"}, user_text=text, user_text_all=text)
        assert out == {"origin": "成都"}, f"合法出发地误杀: {text}"


def test_origin_destination_confusion_blocked():
    """「从西安出发去成都」只支持 origin=西安，不支持 origin=成都。"""
    conv = _conv(profile={"destination": "成都"})
    text = "从西安出发去成都"
    assert _run(conv, {"origin": "西安"}, user_text=text, user_text_all=text) == {"origin": "西安"}
    assert _run(conv, {"origin": "成都"}, user_text=text, user_text_all=text) == {}


def test_origin_negated_declaration_blocked():
    conv = _conv(profile={"destination": "西安"})
    text = "出发地不是成都，我从天津出发"
    assert _run(conv, {"origin": "成都"}, user_text=text, user_text_all=text) == {}
    assert _run(conv, {"origin": "天津"}, user_text=text, user_text_all=text) == {"origin": "天津"}


def test_origin_value_must_appear_in_user_text_all():
    conv = _conv(profile={"destination": "西安"})
    text = "我从天津出发去西安"
    assert _run(conv, {"origin": "成都"}, user_text=text, user_text_all=text) == {}


def test_origin_evidence_from_earlier_turn_is_honored():
    conv = _conv(profile={"destination": "西安"},
                 first_user="我从成都出发")
    out = _run(conv, {"origin": "成都"}, user_text="继续聊聊")
    assert out == {"origin": "成都"}


# ── 5. 纯函数确定性与画像不污染 ──

def test_guard_is_pure_and_deterministic():
    conv = _corrected_conv()
    filtered = dict(STEP4_EXTRACTED)
    snapshot_conv = copy.deepcopy(conv.profile)
    snapshot_filtered = copy.deepcopy(filtered)
    user_text = "继续聊聊"
    user_text_all = _all_user_text(conv) + " " + user_text
    out1 = guard_filtered_profile(conv, filtered, user_text, user_text_all)
    out2 = guard_filtered_profile(conv, filtered, user_text, user_text_all)
    assert out1 == out2
    assert filtered == snapshot_filtered
    assert conv.profile == snapshot_conv
    out1["must_see"].append("污染")
    assert filtered["must_see"] == snapshot_filtered["must_see"]


def test_existing_profile_tombstones_untouched():
    conv = _corrected_conv()
    void_before = copy.deepcopy(conv.profile[VOID_KEY])
    _run(conv, dict(STEP4_EXTRACTED))
    assert conv.profile[VOID_KEY] == void_before
    assert conv.profile["destination"] == "成都"
    assert "hours" not in conv.profile
    assert conv.profile["must_see"] == ["大雁塔"]


def test_guard_handles_empty_and_none_inputs():
    conv = _corrected_conv()
    assert guard_filtered_profile(conv, {}, "", "") == {}
    out = guard_filtered_profile(conv, {"origin": "成都", VOID_KEY: []}, None, None)
    assert out == {}


# ── 6. REAL-GLM-005 STEP4 真实抽取样本 ──

def test_real_glm_step4_sample_all_resurrections_blocked():
    """真实 GLM STEP4 样本（西安/兵马俑/8 小时/origin=成都）离线全拦。"""
    conv = _corrected_conv()
    out = _run(conv, dict(STEP4_EXTRACTED))
    assert "destination" not in out
    assert "origin" not in out
    assert "hours" not in out
    assert out["must_see"] == ["大雁塔"], "兵马俑不得复活"
    assert out["companions"] == "父母"
    assert out["secondary"] == ["美食/感官"]
    assert out["primary_intensity"] == 3


def test_real_glm_step4_after_merge_profile_has_no_old_values():
    """守卫输出经 _merge_profile 后，画像/派生摘要无旧值、无墓碑污染。"""
    from app.services.conversation.profile import _merge_profile
    from wtt_core.profile import profile_summary

    conv = _corrected_conv()
    filtered = _run(conv, dict(STEP4_EXTRACTED))
    merged = _merge_profile(conv.profile, filtered)
    assert merged["destination"] == "成都"
    assert "origin" not in merged
    assert "hours" not in merged
    assert merged["must_see"] == ["大雁塔"]
    assert merged[VOID_KEY] == conv.profile[VOID_KEY]
    summary = profile_summary(merged)
    for old in ("西安", "兵马俑", "8 小时"):
        assert old not in summary


# ── 7. 编排层接入（证据过滤后、_merge_profile 前，两次独立调用） ──

def test_orchestrator_guard_integration_two_calls_and_clean_profile(monkeypatch, tmp_db):
    """编排层接入守卫：真实 STEP4 抽取样本不复活，两次独立调用时序不变。"""
    import app.services.conversation.orchestrator as orch
    from app.services import llm as llm_mod

    conv = _corrected_conv()
    from app.services.conversation import store as convo_store
    convo_store.save_session(conv, user_id=None)

    class FakeLLM:
        def __init__(self):
            self.extract_calls = 0
            self.reply_calls = 0

        def json_chat(self, messages, temperature=0.0):
            self.extract_calls += 1
            assert conv.profile["destination"] == "成都"  # 抽取发生在合并之前
            return dict(STEP4_EXTRACTED)

        def chat_raw(self, messages, temperature=0.3, model=None,
                     tools=None, tool_choice="auto"):
            self.reply_calls += 1
            # 回复上下文读到的必须是守卫+合并后的干净画像（先合并再回复）
            assert conv.profile["destination"] == "成都"
            assert "hours" not in conv.profile
            assert "origin" not in conv.profile
            assert conv.profile["must_see"] == ["大雁塔"]

            class Msg:
                content = "好的，按成都再聊聊。"
                tool_calls = None

            return Msg()

    fake = FakeLLM()
    monkeypatch.setattr(llm_mod, "LLM", lambda: fake)
    monkeypatch.setattr(orch, "LLM", lambda: fake)

    out = orch.chat(conv.session_id, "继续聊聊")
    assert fake.extract_calls == 1
    assert fake.reply_calls == 1
    assert out.profile["destination"] == "成都"
    assert "origin" not in out.profile
    assert "hours" not in out.profile
    assert out.profile["must_see"] == ["大雁塔"]
    assert out.profile[VOID_KEY] == conv.profile[VOID_KEY]
    assert "西安" not in out.messages[-1]["content"]


# ── 8. reviewer 打回修复 1：跨分句替换/引用旧值不得误解禁 ──

def test_past_reference_then_replace_does_not_unblock():
    """「我以前说去西安，现在改成成都」：旧值只是复述，不得解禁。"""
    conv = _corrected_conv([{"field": "destination", "op": "replace", "value": "成都"}])
    out = _run(conv, {"destination": "西安"},
               user_text="我以前说去西安，现在改成成都")
    assert out == {}
    assert "destination" not in out


def test_past_plan_then_delete_does_not_unblock():
    """「之前定的是西安，后来删了」：过去时+后续撤回，不得解禁。"""
    conv = _corrected_conv([{"field": "destination", "op": "replace", "value": "成都"}])
    out = _run(conv, {"destination": "西安"},
               user_text="之前定的是西安，后来删了")
    assert out == {}


def test_cross_clause_replacement_without_past_marker_does_not_unblock():
    """无「以前」但同轮后续分句已替换：前句对旧值的提及不解禁。"""
    conv = _corrected_conv([{"field": "destination", "op": "replace", "value": "成都"}])
    assert _run(conv, {"destination": "西安"},
                user_text="想去西安，现在改成成都") == {}
    assert _run(conv, {"destination": "西安"},
                user_text="西安也去过，以成都为准") == {}


def test_past_reference_hours_and_list_item_do_not_unblock():
    conv = _corrected_conv()
    assert _run(conv, {"hours": 8}, user_text="之前玩8小时，后来删了") == {}
    assert _run(conv, {"must_see": ["兵马俑"]},
                user_text="原来必去兵马俑，后来不要了") == {}


def test_true_change_of_mind_still_unblocks():
    """真改主意仍解禁：过宽单字线索收窄后不得误杀。"""
    conv = _corrected_conv([{"field": "destination", "op": "replace", "value": "成都"}])
    for text in ("还是改去西安吧", "这次就去西安", "我改主意了，还是去西安"):
        assert _run(conv, {"destination": "西安"}, user_text=text) == {
            "destination": "西安"}, f"真改主意被误拦: {text}"


def test_explicit_reaffirm_after_rejection_unblocks():
    conv = _corrected_conv([{"field": "destination", "op": "replace", "value": "成都"}])
    out = _run(conv, {"destination": "西安"},
               user_text="不去西安了，还是改去西安吧")
    assert out == {"destination": "西安"}


# ── 9. reviewer 打回修复 2：「改回」口语与裸数字时长解禁 ──

def test_change_back_colloquial_unblocks():
    conv = _corrected_conv([{"field": "destination", "op": "replace", "value": "成都"}])
    for text in ("改回西安", "换回西安", "还是换回西安吧"):
        assert _run(conv, {"destination": "西安"}, user_text=text) == {
            "destination": "西安"}, f"改回口语被误拦: {text}"


def test_bare_duration_unblocks_hours():
    conv = _corrected_conv()
    assert _run(conv, {"hours": 8}, user_text="8小时") == {"hours": 8}
    assert _run(conv, {"hours": 8}, user_text="玩8小时吧") == {"hours": 8}
    assert _run(conv, {"hours": 3}, user_text="三小时") == {"hours": 3}


def test_duration_negation_and_replacement_still_blocked():
    conv = _corrected_conv()
    for text in ("8小时改成6小时", "不玩8小时了", "不是8小时", "8小时删了"):
        assert _run(conv, {"hours": 8}, user_text=text) == {}, f"否定语境误放: {text}"


def test_change_back_list_item_unblocks():
    conv = _corrected_conv([{"field": "must_see", "op": "remove_value", "value": "兵马俑"}])
    out = _run(conv, {"must_see": ["大雁塔", "兵马俑"]},
               user_text="改回兵马俑")
    assert out == {"must_see": ["大雁塔", "兵马俑"]}


# ── 10. reviewer 打回修复 3：origin「X 是/为出发地」证据 ──

def test_origin_x_is_departure_legal():
    for text in ("成都是出发地", "成都为出发地", "成都作为出发地",
                 "从成都出发去西安"):
        conv = _conv(profile={"destination": "西安"})
        out = _run(conv, {"origin": "成都"}, user_text=text, user_text_all=text)
        assert out == {"origin": "成都"}, f"合法出发地被误杀: {text}"


def test_origin_negation_and_confusion_still_blocked():
    conv = _conv(profile={"destination": "西安"})
    for text in ("出发地不是成都", "从西安出发去成都", "想去成都玩"):
        assert _run(conv, {"origin": "成都"}, user_text=text,
                    user_text_all=text) == {}, f"无证据 origin 误放: {text}"


# ── 11. FIX-B4：同轮后续替换/撤回按字段或按旧值就近隔离 ──

def test_duration_revoke_does_not_guilt_destination():
    """「还是改去西安吧，8小时改成6小时」：后半句改时长不连坐目的地；hours=8 仍被拦。"""
    conv = _corrected_conv()
    out = _run(conv, {"destination": "西安", "hours": 8},
               user_text="还是改去西安吧，8小时改成6小时")
    assert out == {"destination": "西安"}
    assert out.get("hours") is None


def test_destination_revoke_does_not_guilt_duration():
    """改目的地的替换分句不连坐时长字段的解禁。"""
    conv = _corrected_conv()
    out = _run(conv, {"destination": "西安", "hours": 8},
               user_text="玩8小时吧，把目的地改成成都")
    assert out == {"hours": 8}
    assert "destination" not in out


def test_field_scoped_revoke_is_pure_deterministic_and_clause_order_stable():
    """纯函数确定性 + 字段隔离不受分句顺序影响；墓碑与输入不被污染。"""
    conv = _corrected_conv()
    filtered = {"destination": "西安", "hours": 8}
    snapshot_conv = copy.deepcopy(conv.profile)
    snapshot_filtered = copy.deepcopy(filtered)
    a = _run(conv, filtered, user_text="还是改去西安吧，8小时改成6小时")
    b = _run(conv, filtered, user_text="还是改去西安吧，8小时改成6小时")
    c = _run(conv, filtered, user_text="8小时改成6小时，还是改去西安吧")
    assert a == b == c == {"destination": "西安"}
    assert filtered == snapshot_filtered
    assert conv.profile == snapshot_conv


def test_field_scoped_revoke_keeps_overloose_invariants():
    """按字段隔离不得回退防过松不变量：过去时/引用/同轮替换仍不解禁目的地。"""
    conv = _corrected_conv([{"field": "destination", "op": "replace", "value": "成都"}])
    for text in (
        "我以前说去西安，现在改成成都",
        "之前定的是西安，后来删了",
        "想去西安，现在改成成都",
        "西安也去过，以成都为准",
    ):
        assert _run(conv, {"destination": "西安"}, user_text=text) == {}, \
            f"防过松不变量回退: {text}"


def test_field_scoped_revoke_keeps_duration_negation_blocked():
    """时长自身的否定/替换语境仍拦住 hours=8，不被字段隔离误放。"""
    conv = _corrected_conv()
    for text in ("8小时改成6小时", "不玩8小时了", "不是8小时", "8小时删了", "不去西安了"):
        filtered = {"destination": "西安"} if text == "不去西安了" else {"hours": 8}
        assert _run(conv, filtered, user_text=text) == {}, f"否定语境误放: {text}"


# ── 12. FIX-C1：clear 只作废旧值 + 空撤回标记/origin 分句不连坐 ──

def test_s04_change_mind_with_following_origin_clause_unblocks():
    """S04 回归：「还是改去西安吧，从天津出发」解禁 destination=西安 且放行 origin=天津。"""
    conv = _corrected_conv()  # destination 西安→成都 墓碑，old_value=西安
    out = _run(conv, {"destination": "西安", "origin": "天津"},
               user_text="还是改去西安吧，从天津出发")
    assert out == {"destination": "西安", "origin": "天津"}


def test_s10_clear_companions_allows_friend_and_blocks_old_parents():
    """S10 回归：companions 被 clear（旧值父母）后，朋友可写入，父母无本轮重提仍被拦。"""
    conv = _corrected_conv([{"field": "companions", "op": "clear"}])
    assert corr.void_entries(conv.profile)[0]["old_value"] == "父母"
    out = _run(conv, {"companions": "朋友", "hours": 5},
               user_text="改成和朋友一起去，玩5小时")
    assert out == {"companions": "朋友", "hours": 5}
    assert _run(conv, {"companions": "父母"},
                user_text="改成和朋友一起去，玩5小时") == {}
    assert _run(conv, {"companions": "父母"}, user_text="继续聊聊") == {}


def test_s10_clear_null_companions_r1_exact_case_allows_new_values():
    """S10 真实 R1 细节：首轮未抽出 companions 导致 clear old_value=None，后续新值不被封。"""
    conv = _conv(profile={"destination": "西安", "hours": 8},
                 first_user="想去西安，玩8小时")
    corr.apply_profile_corrections(conv, {"corrections": [
        {"field": "companions", "op": "clear"},
        {"field": "hours", "op": "clear"},
    ]})
    out = _run(conv, {"companions": "朋友", "hours": 5},
               user_text="改成和朋友一起去，玩5小时")
    assert out == {"companions": "朋友", "hours": 5}


def test_clear_old_values_never_resurrect_without_affirmative_remention():
    """clear 旧值本身（标量、列表项、数字串）在无本轮肯定重提时不复活。"""
    conv = _corrected_conv([
        {"field": "companions", "op": "clear"},
        {"field": "hours", "op": "clear"},
        {"field": "must_see", "op": "clear"},
    ])
    assert _run(conv, {"companions": "父母", "hours": 8,
                       "must_see": ["兵马俑"]}) == {}
    out = _run(conv, {"companions": "父母", "hours": 8,
                      "must_see": ["大雁塔", "新景点"]},
               user_text="还是和父母一起去吧")
    assert out == {"companions": "父母", "must_see": ["新景点"]}


def test_empty_revoke_scope_does_not_guilt_other_fields_or_rementions():
    """后续分句无撤回/替换标记（_revoke_scopes 为空）时只按本字段就近否定判断，不整轮撤回。"""
    conv = _corrected_conv()
    # 纯数字时长后续分句「玩5小时」也不连坐列表项的肯定重提解禁
    conv_list = _conv(profile={"must_see": ["兵马俑"]})
    corr.apply_profile_corrections(conv_list, {"corrections": [
        {"field": "must_see", "op": "remove_value", "value": "兵马俑"}]})
    out = _run(conv_list, {"must_see": ["兵马俑"]},
               user_text="还是想去兵马俑，玩5小时")
    assert out == {"must_see": ["兵马俑"]}
    # origin 类分句（从 X 出发 / X 是出发地）与 destination/hours/companions 无关
    for origin_clause in ("从天津出发", "天津是出发地", "出发地是天津"):
        out = _run(conv, {"destination": "西安", "hours": 8, "companions": "父母"},
                   user_text=f"还是改去西安吧，{origin_clause}，玩8小时，还是和父母一起去")
        assert out == {"destination": "西安", "hours": 8, "companions": "父母"}, \
            f"origin 分句连坐误拦: {origin_clause}"


def test_empty_revoke_scope_keeps_untargeted_revoke_and_overloose_blocked():
    """空作用域修复不得放宽：未指明对象的撤回标记、防过松 4 反例与否定语境仍全部拦截。"""
    conv = _corrected_conv([{"field": "destination", "op": "replace", "value": "成都"}])
    assert _run(conv, {"destination": "西安"},
                user_text="想去西安，后来删了") == {}
    for text in ("我以前说去西安，现在改成成都", "之前定的是西安，后来删了",
                 "想去西安，现在改成成都", "西安也去过，以成都为准",
                 "不去西安了", "西安改成成都"):
        assert _run(conv, {"destination": "西安"}, user_text=text) == {}, \
            f"防过松/否定语境回退: {text}"
