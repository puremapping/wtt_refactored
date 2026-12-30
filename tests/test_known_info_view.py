"""KnownInfoView 纯视图函数 —— 005 T005/T006

覆盖 data-model §1/§2、contracts K4、research R3：

  - `groups[]`：仅含当前有值的**公开**字段，按 scalar/list 分组，label 为
    服务端中文常量；`summary` 只读（editable=False），其余结构化字段可编辑。
  - `missing[]`：字段级缺口（primary/destination/hours/companions +
    I3-C 的 origin），与 `_is_ready` / 004 guidance 的字段条件一致；
    primary/hours/companions 标 `blocking_ready=True`（destination 与
    origin 不阻塞 ready，origin 优先级最低）。
  - 最小暴露：`_` 前缀键、`guidance`、策略/评估/密钥字段一律不出现。
  - 空画像 → `empty=True`。
  - 纯函数：零 LLM、零网络、零 DB；不改入参；同输入同输出。

零真实 LLM、零网络、零真实 `data/wtt.db`。
"""
import json

import pytest

from app.services.conversation import known_info as ki
from wtt_core.profile import MOTIVATIONS


# ── 服务端常量（视图的展示契约）──
# I3-C：origin（出发地）为**非阻塞**缺口，优先级低于既有四字段。
GAP_FIELDS = {"primary", "destination", "hours", "companions", "origin"}


def _view(profile, turn=1, ready=False):
    return ki.build_known_info_view(profile, turn, ready)


def _fields(view):
    return [g["field"] for g in view["groups"]]


def _gap_fields(view):
    return [m["field"] for m in view["missing"]]


# ── 空态 ──

def test_empty_profile_is_empty_state():
    """空画像 → empty=True，无分组，五项缺口全在（含 I3-C origin）。"""
    v = _view({}, turn=0, ready=False)
    assert v["empty"] is True
    assert v["groups"] == []
    assert set(_gap_fields(v)) == GAP_FIELDS
    assert v["ready"] is False
    assert v["turn"] == 0


def test_only_internal_fields_is_empty_state():
    """只有 `_` 内部字段 → 仍为空态（内部字段不构成已知事实）。"""
    v = _view({"_turns": 3, "_delegated_to": {"name": "x"}}, turn=3, ready=True)
    assert v["empty"] is True
    assert v["groups"] == []


def test_empty_false_when_any_public_fact():
    """有任何公开事实 → empty=False。"""
    v = _view({"destination": "成都"}, turn=1, ready=False)
    assert v["empty"] is False


# ── 分组 ──

def test_groups_split_scalar_and_list():
    """scalar / list 两类分组，list_field 标记正确。"""
    v = _view({
        "destination": "成都",
        "primary": "美食/感官",
        "must_see": ["大熊猫基地", "宽窄巷子"],
        "interests": ["咖啡馆"],
    })
    kinds = {g["field"]: g["kind"] for g in v["groups"]}
    assert kinds["destination"] == "scalar"
    assert kinds["primary"] == "scalar"
    assert kinds["must_see"] == "list"
    assert kinds["interests"] == "list"

    flags = {g["field"]: g["list_field"] for g in v["groups"]}
    assert flags["must_see"] is True
    assert flags["interests"] is True
    assert flags["destination"] is False
    assert flags["primary"] is False


def test_groups_only_contain_public_fields_with_values():
    """groups 只含当前有值的公开字段。"""
    v = _view({"destination": "成都", "origin": "", "pace": "紧凑",
               "avoid": []})
    assert set(_fields(v)) == {"destination", "pace"}
    for g in v["groups"]:
        assert not g["field"].startswith("_")


def test_list_values_are_lists_of_strings():
    """列表字段的 value 是 list[str]。"""
    v = _view({"must_see": ["大熊猫基地", "宽窄巷子"]})
    g = next(x for x in v["groups"] if x["field"] == "must_see")
    assert g["value"] == ["大熊猫基地", "宽窄巷子"]
    assert all(isinstance(x, str) for x in g["value"])


def test_scalar_values_are_cleaned_strings():
    """标量字段的 value 是清洗后的字符串（去占位词）。"""
    v = _view({"destination": "  成都  "})
    g = next(x for x in v["groups"] if x["field"] == "destination")
    assert g["value"] == "成都"
    assert isinstance(g["value"], str)


def test_summary_is_read_only():
    """summary 只读不可编辑；其余结构化字段可编辑。"""
    v = _view({"summary": "成都 · 和父母一起", "destination": "成都"})
    editable = {g["field"]: g["editable"] for g in v["groups"]}
    assert editable["summary"] is False
    assert editable["destination"] is True


def test_labels_are_server_chinese_constants():
    """label 是服务端中文常量，不来自用户文本。"""
    v = _view({"destination": "成都", "hours": 8, "companions": "父母",
               "primary": "美食/感官", "must_see": ["大熊猫基地"]})
    labels = {g["field"]: g["label"] for g in v["groups"]}
    for field, label in labels.items():
        assert label, f"{field} 缺 label"
        assert all("一" <= ch <= "鿿" for ch in label), label
    assert labels["destination"] == "目的地"
    assert labels["hours"] == "可用时长"
    assert labels["companions"] == "同伴"
    assert labels["primary"] == "主动机"
    assert labels["must_see"] == "必去"

    for m in v["missing"]:
        assert m["label"]


def test_groups_do_not_leak_internal_or_strategy_fields():
    """`_` 前缀 / guidance / strategy / persona / 密钥一律不出现。"""
    profile = {
        "destination": "成都",
        "_turns": 5,
        "_delegated_to": {"name": "文旅局"},
        "guidance": {"action": "offer_scene_options"},
        "strategy_mode": "guided",
        "strategy_version": "guided.v1",
        "persona": "foodie",
        "ground_truth": {"destination": "成都"},
        "api_key": "sk-secret",
        "secret_key": "sk-secret",
    }
    v = _view(profile)
    blob = json.dumps(v, ensure_ascii=False)
    for banned in ("_turns", "_delegated_to", "guidance", "strategy_mode",
                   "strategy_version", "persona", "ground_truth",
                   "api_key", "secret_key", "sk-secret"):
        assert banned not in blob, f"泄露内部字段 {banned}"
    assert set(_fields(v)) == {"destination"}


def test_no_underscore_keys_anywhere_in_view():
    """整个视图 JSON 不得出现 `_` 前缀键。"""
    v = _view({"destination": "成都", "_turns": 2, "must_see": ["x"]})
    for key in v:
        assert not key.startswith("_")
    for g in v["groups"]:
        for key in g:
            assert not key.startswith("_")
    for m in v["missing"]:
        for key in m:
            assert not key.startswith("_")


# ── 缺口 ──

def test_missing_fields_and_blocking_flags():
    """缺口字段集合固定；primary/hours/companions 阻塞 ready，destination/origin 不阻塞。"""
    v = _view({"destination": "成都"}, turn=1, ready=False)
    assert set(_gap_fields(v)) == {"primary", "hours", "companions", "origin"}
    blocking = {m["field"]: m["blocking_ready"] for m in v["missing"]}
    assert blocking["primary"] is True
    assert blocking["hours"] is True
    assert blocking["companions"] is True
    assert blocking["origin"] is False

    v2 = _view({"primary": "美食/感官", "hours": 8, "companions": "父母"},
               turn=1, ready=False)
    assert set(_gap_fields(v2)) == {"destination", "origin"}
    assert v2["missing"][0]["blocking_ready"] is False


def test_missing_priority_is_stable_and_ordered():
    """缺口优先级：数字越小越优先，且顺序稳定（origin 最低，I3-C）。"""
    v = _view({}, turn=0, ready=False)
    prio = {m["field"]: m["priority"] for m in v["missing"]}
    assert prio["primary"] == 1
    assert prio["hours"] == 2
    assert prio["companions"] == 3
    assert prio["destination"] == 4
    assert prio["origin"] == 5
    order = [m["field"] for m in v["missing"]]
    assert order == sorted(order, key=lambda f: prio[f])


def test_richness_fields_never_become_gaps():
    """丰富性字段（pace/secondary/interests/avoid/must_see/强度）不进缺口；
    origin 例外（I3-C）：作为非阻塞缺口出现，且不影响其他丰富性字段。"""
    v = _view({"primary": "美食/感官", "destination": "成都", "hours": 8,
               "companions": "父母", "origin": "", "pace": "",
               "secondary": [], "interests": [], "avoid": [],
               "must_see": [], "primary_intensity": 0})
    assert _gap_fields(v) == ["origin"]
    assert v["missing"][0]["blocking_ready"] is False


def test_placeholder_values_count_as_missing():
    """占位词（未知/随便/都行）视为缺失。"""
    v = _view({"primary": "美食/感官", "destination": "未知",
               "hours": 8, "companions": "随便"})
    assert set(_gap_fields(v)) == {"destination", "companions", "origin"}


def test_invalid_hours_counts_as_missing():
    """越界 hours（>12）视为缺失（`_norm_hours` 归一后为空）。"""
    v = _view({"primary": "美食/感官", "destination": "成都",
               "hours": 15, "companions": "父母"})
    assert "hours" in _gap_fields(v)


def test_invalid_primary_counts_as_missing():
    """非七类动机的 primary 视为缺失。"""
    v = _view({"primary": "随便逛逛", "destination": "成都",
               "hours": 8, "companions": "父母"})
    assert "primary" in _gap_fields(v)


# ── 与 004 guidance / _is_ready 的字段条件一致 ──

def _guidance_gap_fields(profile):
    """从 004 guidance 决策里抽出它认为「缺」的字段。"""
    from app.services.conversation.guidance import build_guidance_decision

    d = build_guidance_decision(profile, 1, "", False)
    out = set()
    if d is None:
        return out
    if d.target_gap:
        out.add(d.target_gap)
    for rc in d.reason_codes:
        if rc == "no_primary":
            out.add("primary")
        elif rc == "no_hours":
            out.add("hours")
        elif rc == "no_companions":
            out.add("companions")
        elif rc == "destination_open":
            out.add("destination")
    return out


def _guidance_field_missing(profile, field):
    """004 guidance 的**字段级**缺失条件（不看它当前追问哪个）。"""
    from wtt_core.profile import clean_field_value

    if field == "primary":
        return profile.get("primary") not in MOTIVATIONS
    if field == "destination":
        return not clean_field_value(profile.get("destination"))
    if field == "companions":
        return not clean_field_value(profile.get("companions"))
    if field == "hours":
        return not profile.get("hours")
    raise AssertionError(f"未知字段 {field}")


_PROFILES = [
    {},
    {"destination": "成都"},
    {"primary": "美食/感官"},
    {"primary": "美食/感官", "destination": "成都"},
    {"primary": "美食/感官", "destination": "成都", "hours": 8},
    {"primary": "美食/感官", "destination": "成都", "companions": "父母"},
    {"primary": "美食/感官", "destination": "成都", "hours": 8,
     "companions": "父母"},
    {"primary": "美食/感官", "destination": "成都", "hours": 4},
    {"destination": "成都", "hours": 6, "companions": "朋友"},
]


def test_missing_field_set_is_subset_of_guidance_gap_fields(tmp_db):
    """视图不另造字段：缺口字段 ⊆ 004 guidance 认识的字段全集。"""
    for p in _PROFILES:
        v = _view(p)
        gaps = set(_gap_fields(v))
        assert gaps <= GAP_FIELDS, gaps


def test_every_guidance_gap_appears_in_view(tmp_db):
    """guidance 判定的缺口字段必须出现在视图缺口里（不漂移、不漏报）。"""
    for p in _PROFILES:
        guidance_gaps = _guidance_gap_fields(p)
        if not guidance_gaps:
            continue
        v = _view(p)
        assert guidance_gaps <= set(_gap_fields(v)), (p, guidance_gaps)


def test_gap_field_universe_equals_guidance_universe(tmp_db):
    """视图可能出现的缺口字段全集 == guidance 可能报告的字段全集。"""
    universe = set()
    for p in _PROFILES:
        universe |= _guidance_gap_fields(p)
        universe |= set(_gap_fields(_view(p)))
    assert universe == GAP_FIELDS


def test_gap_field_conditions_match_guidance(tmp_db):
    """同一字段的「缺失」判定与 guidance 的字段条件一致。

    ⚠️ hours 例外：视图按 data-model §2.2 用 `_norm_hours` 判「无有效时长」，
    guidance 用真值判断。`_merge_profile` 只会写入 1–12 的归一值，
    越界值进不了真实画像，故此处只在归一值范围内比对。
    """
    for p in _PROFILES:
        v = _view(p)
        view_gaps = set(_gap_fields(v))
        for field in ("primary", "destination", "companions", "hours"):
            if field == "hours":
                h = p.get("hours")
                if h is not None and not (1 <= int(h) <= 12):
                    continue
            guidance_missing = _guidance_field_missing(p, field)
            assert (field in view_gaps) == guidance_missing, (p, field)


def test_ready_flag_follows_is_ready_conditions():
    """视图 ready/turn 直接取会话值；字段条件与 `_is_ready` 一致。"""
    from app.services.conversation.profile import _is_ready

    profile = {"primary": "美食/感官", "hours": 8, "_turns": 3}
    assert _is_ready(profile) is True
    v = _view(profile, turn=3, ready=True)
    assert v["ready"] is True
    assert v["turn"] == 3

    profile2 = {"primary": "美食/感官", "_turns": 3}
    assert _is_ready(profile2) is False
    v2 = _view(profile2, turn=3, ready=False)
    assert v2["ready"] is False
    assert "hours" in _gap_fields(v2)


# ── 纯函数性质 ──

def test_view_is_deterministic():
    """同输入同输出。"""
    p = {"destination": "成都", "primary": "美食/感官", "hours": 8}
    assert _view(p) == _view(p)


def test_view_does_not_mutate_input():
    """不改入参。"""
    p = {"destination": "成都", "must_see": ["大熊猫基地"]}
    snapshot = json.dumps(p, ensure_ascii=False, sort_keys=True)
    _view(p, turn=2, ready=True)
    assert json.dumps(p, ensure_ascii=False, sort_keys=True) == snapshot


def test_view_touches_no_database(monkeypatch):
    """零 DB：DB 连接被替换成会炸的桩，视图仍能算出来。"""
    import app.core.db as db_module

    def _boom(*a, **kw):
        raise AssertionError("视图函数不得触库")

    monkeypatch.setattr(db_module, "connect", _boom)
    v = _view({"destination": "成都", "primary": "美食/感官"}, turn=2, ready=True)
    assert v["groups"]


def test_view_shape_matches_contract():
    """输出形状符合 K4：empty/ready/turn/groups/missing。"""
    v = _view({"destination": "成都"}, turn=4, ready=True)
    assert set(v) == {"empty", "ready", "turn", "groups", "missing"}
    for g in v["groups"]:
        assert set(g) == {"field", "label", "kind", "value", "editable",
                          "list_field"}
    for m in v["missing"]:
        assert set(m) == {"field", "label", "priority", "blocking_ready"}


def test_module_exports_view_builder():
    """包层 additive 导出视图函数。"""
    import app.services.conversation as convo_pkg

    assert hasattr(convo_pkg, "build_known_info_view")
    assert "build_known_info_view" in convo_pkg.__all__
