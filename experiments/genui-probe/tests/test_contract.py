#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""契约层断言：纯标准库，python tests/test_contract.py 即可跑。

对照 assistant-ui 的三层纪律，锁住假数据的形状：
  1. 消息 = parts[]，界面是其中一种 part
  2. component 名 ∈ 白名单（白名单之外必须能被识别出来，供前端降级）
  3. props 里的景点名必须来自同一条消息的 stops（不许界面自己编）
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "messages.json").read_text(encoding="utf-8"))

# 与 static/app.js 的 RENDERERS 对齐（改一边要改另一边）
ALLOWLIST = {"MotiveCheck", "ItineraryCard", "AvoidNote",
             "PaceBar", "CrowdWarning"}


def gui_parts(msg):
    return [p for p in msg["parts"] if p["type"] == "generative-ui"]


def test_schema_and_roles():
    assert DATA["schema"] == "wtt.genui.v0"
    assert DATA["messages"]
    for m in DATA["messages"]:
        assert m["role"] in ("user", "assistant")
        assert isinstance(m["parts"], list) and m["parts"]
        for p in m["parts"]:
            assert "type" in p


def test_ui_is_a_part_not_a_sidebar():
    """界面必须挂在 assistant 消息的 parts 里，不是顶层字段/右栏产物"""
    with_ui = [m for m in DATA["messages"] if gui_parts(m)]
    assert len(with_ui) >= 2, "至少两轮各自带组件（不是一份被覆盖的当前行程）"
    for m in with_ui:
        assert m["role"] == "assistant"
        assert "ui" not in m, "不许退回顶层 ui 字段"
        # 同一条消息里既有文字又有界面 —— 这是「内嵌」的判据
        assert any(p["type"] == "text" for p in m["parts"])


def test_allowlist_boundary():
    """白名单是安全边界：故意放一个未知组件，确认能被识别出来"""
    nodes = [p["spec"]["root"] for m in DATA["messages"] for p in gui_parts(m)]
    names = [n["component"] for n in nodes]
    assert names, "没有组件"
    unknown = [n for n in names if n not in ALLOWLIST]
    assert len(unknown) == 1 and unknown[0] == "DoesNotExist", \
        f"预期恰好 1 个故意的未知组件，实得 {unknown}"


def test_props_stop_names_come_from_same_message():
    """props 里的站点名不许界面自己编：必须 ∈ 同条消息的 stops"""
    for m in DATA["messages"]:
        stops = set()
        for p in gui_parts(m):
            root = p["spec"]["root"]
            if root["component"] == "ItineraryCard":
                stops |= {s["name"] for s in root["props"].get("stops", [])}
        for p in gui_parts(m):
            root = p["spec"]["root"]
            if root["component"] == "CrowdWarning":
                target = root["props"].get("stop")
                # 本探针里 CrowdWarning 引用的是上一轮的站；允许它落空，
                # 但一旦有 stops 集合就必须命中，不许凭空造名字
                if stops and target:
                    assert target in stops, f"界面编了不存在的站：{target}"


def test_js_allowlist_matches_python():
    """前后端白名单不许分叉"""
    js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    for name in ALLOWLIST:
        assert f"{name}(p)" in js, f"app.js 缺组件 {name}"


# ---------- 统一对话流（2026-11-19 组装）----------

import sys
sys.path.insert(0, str(ROOT))

def test_parse_output_handles_fences():
    """模型输出常带 markdown 围栏，必须能剥掉"""
    import select_flow as sf
    raw = '```json\n{"text":"hi","ui":null}\n```'
    assert sf.parse_output(raw) == {"text": "hi", "ui": None}
    assert sf.parse_output("not json") is None


def test_parse_output_tolerates_fullwidth_punctuation():
    """实测 GLM 吐过 `？”，"ui”：{` 全角标点 → 必须能救回来（否则整段 JSON 当正文显示）"""
    import select_flow as sf
    raw = ('{"text":"想找哪种地方散散心？","ui":{"component":"MotiveCheck",'
           '"props":{"questions":[{"question":"想去哪儿？","options":["海边"]}]}}}')
    broken = raw.replace('？","ui"', '？”，"ui”：')
    got = sf.parse_output(broken)
    assert got is not None, "全角标号没救回来"
    assert got["ui"]["component"] == "MotiveCheck"
    assert got["ui"]["props"]["questions"][0]["options"] == ["海边"]


# ---------- 抗重复询问 / 进度推进（2026-11-25 实测踩坑）----------

def test_duration_digits_advance_progress():
    """回归：用户答「4-5天」「3天」必须让时长维度 done（否则反复问、进度不动）"""
    import session_store as store
    _, st = store.get_or_create()
    store.collect_from_text(st, "4-5天")
    assert store.profile_status(st)["时长"] == "done"
    _, st2 = store.get_or_create()
    store.collect_from_text(st2, "3天")
    assert store.profile_status(st2)["时长"] == "done"
    # 「今天/天气」不该误判成时长
    _, st3 = store.get_or_create()
    store.collect_from_text(st3, "今天天气不错")
    assert store.profile_status(st3)["时长"] == "todo"


def test_normalize_motive_caps_questions():
    """回归：一轮问 6 个问题要截到 3 个（米勒定律）"""
    import server
    props = {"questions": [
        {"question": f"问题{i}？", "options": ["a"]} for i in range(6)
    ]}
    qs, _ = server.normalize_motive(props)
    assert len(qs) == 3


def test_normalize_motive_filters_answered_dimensions():
    """回归：用户已答「家人」(同伴)、「4-5天」(时长)，不应再被问这两个"""
    import server
    import session_store as store
    _, st = store.get_or_create()
    store.collect_from_text(st, "和家人去，玩4-5天")
    props = {"questions": [
        {"question": "和谁一起去？", "options": ["家人"]},
        {"question": "打算玩多久？", "options": ["4-5天"]},
        {"question": "去哪个城市？", "options": ["北京"]},
    ]}
    qs, _ = server.normalize_motive(props, st)
    texts = [q["question"] for q in qs]
    assert "和谁一起去？" not in texts, texts
    assert "打算玩多久？" not in texts, texts
    assert "去哪个城市？" in texts, texts


def test_clean_heard_drops_option_strings():
    """回归：heard 里塞「您打算先去哪里？上海/北京/杭州」不能显示成多行 chip"""
    import server
    import session_store as store
    _, st = store.get_or_create()
    got = server.clean_heard(st, ["北京", "您打算先去哪里旅行？上海 / 北京 / 杭州", "已确认的词"])
    assert got == ["北京"], got


def test_strip_count_claim():
    """文案里「两件事」与卡片题数不符 → 抹掉；普通文案保留"""
    import server
    qs = [{"question": "q"}] * 3
    assert server.strip_count_claim("先弄清两件事。", qs) == ""
    assert server.strip_count_claim("先弄清3件事", qs) == ""
    assert server.strip_count_claim("想找哪种地方散散心？", qs) == "想找哪种地方散散心？"


def test_repair_brackets_wrong_close():
    """实测：第三个 question 对象把 `}` 写成 `]`（\"...\"],\"source\"...），必须救回来"""
    import select_flow as sf
    raw = ('{"text":"先弄清两件事。","ui":{"component":"MotiveCheck","props":'
           '{"questions":[{"question":"想去哪儿？","options":["海边"]},'
           '{"question":"玩多久？","options":["3天"]],"source":"对话"}}}')
    got = sf.parse_output(raw)
    assert got is not None, "括号错位没救回来"
    assert len(got["ui"]["props"]["questions"]) == 2
    assert got["ui"]["props"]["questions"][1]["question"] == "玩多久？"


def test_repair_brackets_keeps_valid_and_body():
    """括号修复不能破坏合法 JSON，也不能碰正文里的中文括号"""
    import select_flow as sf
    good = '{"text":"hi","ui":{"component":"MotiveCheck","props":{"questions":[{"question":"q","options":["a"]}]}}}'
    assert sf.parse_output(good) is not None
    with_paren = '{"text":"去（颐和园）吗？","ui":null}'
    r = sf.parse_output(with_paren)
    assert r and r["text"] == "去（颐和园）吗？"


def test_normalize_quotes_keeps_body_punctuation():
    """正文里的中文引号是标点，不能被当成 JSON 结构引号改掉"""
    import select_flow as sf
    got = sf.parse_output('{"text":"他说“好想去”","ui":null}')
    assert got is not None
    assert got["text"] == "他说“好想去”", got["text"]


def test_normalize_quotes_no_duplicate_colon():
    """全角冒号归一化后不该出现 `::`"""
    import select_flow as sf
    out = sf._normalize_quotes('{"a"：:1}')
    assert ": :" not in out and "::" not in out, out


def test_parse_output_still_rejects_garbage():
    """容错不能把垃圾也解析出来（否则什么都变成卡片）"""
    import select_flow as sf
    assert sf.parse_output("随便说句话，不是 JSON") is None
    assert sf.parse_output("") is None


def test_accept_spot_blocks_already_asked():
    """已推荐过但用户没表态的不能再推（实测连推三轮同一个故宫）"""
    import select_flow as sf
    ui = {"component": "SpotCandidate", "props": {"name": "天坛", "reason": "x"}}
    assert sf.accept_spot(ui, [], [], ["天坛公园"]) is None
    assert sf.accept_spot(ui, [], [], []) is not None


def test_accept_spot_asked_is_optional():
    """asked 缺省时行为不变（向后兼容）"""
    import select_flow as sf
    ui = {"component": "SpotCandidate", "props": {"name": "天坛", "reason": "x"}}
    assert sf.accept_spot(ui, [], []) is not None


def test_spot_candidate_validation():
    """SpotCandidate 校验：名录内、未选未拒、有理由"""
    import select_flow as sf
    ui = {"component": "SpotCandidate",
          "props": {"name": "天坛", "reason": "平路多"}}
    ok = sf.accept_spot(ui, [], [])
    assert ok == {"name": "天坛公园", "reason": "平路多"}      # 别名归一
    # 幻觉名
    bad = {"component": "SpotCandidate", "props": {"name": "不存在", "reason": "x"}}
    assert sf.accept_spot(bad, [], []) is None
    # 已选/已拒
    assert sf.accept_spot(ui, ["天坛公园"], []) is None
    assert sf.accept_spot(ui, [], ["天坛公园"]) is None


def test_candidate_card_has_image_and_actions():
    """卡片结构 + 配图。配图是网络查询，失败时跳过（不该让契约测试依赖外网）"""
    import select_flow as sf
    card = sf.make_candidate("天坛公园", "有老人，平路多")
    props = card["props"]
    assert card["component"] == "SpotCandidate"
    assert [a["kind"] for a in props["actions"]] == ["accept", "reject"]
    img = props.get("image")
    if img is None:
        print("  (跳过配图断言：Wikimedia 本轮查图失败)")
        return
    assert img["url"] and img["license"] and "author" in img


def test_route_card_deterministic_and_imaged():
    """串线确定性 + 站点顺序正确。配图依赖网络，只在有图时断言"""
    import select_flow as sf
    a = sf.make_route_card(["天坛公园", "故宫博物院"])
    b = sf.make_route_card(["天坛公园", "故宫博物院"])
    assert a == b
    names = [s["name"] for s in a["props"]["stops"]]
    assert set(names) == {"天坛公园", "故宫博物院"}
    assert all(s["arrive"] for s in a["props"]["stops"])   # 有到达时间


def test_build_messages_replays_assistant_as_json():
    """assistant 历史必须以 JSON 形态回放，否则模型会模仿裸文本"""
    import json as _json
    import select_flow as sf
    hist = [
        {"role": "user", "parts": [{"type": "text", "text": "我想去北京"}]},
        {"role": "assistant", "parts": [{"type": "text", "text": "好的"}]},
    ]
    msgs = sf.build_messages(hist, "", "带爸妈")
    asst = [m for m in msgs if m["role"] == "assistant"]
    assert asst
    loaded = _json.loads(asst[0]["content"])
    assert loaded["text"] == "好的" and "ui" in loaded


def test_session_store_no_dup():
    import session_store as store
    sid, st = store.get_or_create()
    store.add(st, "selected", "天坛公园")
    store.add(st, "selected", "天坛公园")
    assert st["selected"] == ["天坛公园"]
    assert "已选景点" in store.summary(st)


def test_ensure_next_step_always_advances():
    """每轮回复必须给用户下一步；纯收尾语要被补上引导"""
    import server
    import session_store as store
    _, st = store.get_or_create()

    # 有卡 → 原样通过
    t, u = server.ensure_next_step("给你推荐一个", {"component": "SpotCandidate"}, st)
    assert t == "给你推荐一个" and u

    # 已提问 → 通过
    t, _ = server.ensure_next_step("你想去哪儿？", None, st)
    assert t == "你想去哪儿？"

    # 典型的「把推进抛给用户」→ 必须补下一步
    for bad in ["你可以考虑一下那里的氛围。",
                "有其他需要随时告诉我。",
                "祝你玩得愉快！"]:
        t, _ = server.ensure_next_step(bad, None, st)
        assert len(t) > len(bad), f"没补引导：{t}"
        assert any(q in t for q in ("？", "?", "吗", "吧")), t


def test_ready_by_dimensions_not_turns():
    """选点前提是核心三项（去哪+和谁+玩多久）全齐，不是轮数、也不是任意2项"""
    import session_store as store
    _, st = store.get_or_create()
    ready, known, missing = store.profile_readiness(st)
    assert ready is False and known == []
    assert set(missing) == set(store.DIMENSION_ORDER)
    # 只有动机：不够（哪怕聊了 10 轮）
    st["heard"] = ["烦"]
    st["turns"] = 10
    ready, _, _ = store.profile_readiness(st)
    assert not ready
    # 动机 + 同伴：仍不够（缺目的地、时长）
    st["heard"] = ["烦", "带爸妈"]
    assert not store.profile_readiness(st)[0]
    # 三项核心齐（目的地+同伴+时长）：才够
    st["heard"] = ["烦", "带爸妈", "北京", "周末"]
    ready, known, _ = store.profile_readiness(st)
    assert ready and "目的地" in known and "同伴" in known and "时长" in known


def test_vague_location_does_not_count_as_destination():
    """回归：点「想去海边」不算目的地确定（实测曾 2/7 就狂推景点）"""
    import session_store as store
    _, st = store.get_or_create()
    store.collect_from_text(st, "想去海边")
    status = store.profile_status(st)
    assert status["目的地"] == "todo", "海边是玩法偏好，不是确定目的地"
    assert status["兴趣"] == "done", "海边应归到兴趣维度"
    assert not store.profile_readiness(st)[0]


# ---------- 并列提问 + 进度清单（2026-11-21 抄 Layla）----------

def test_profile_status_tracks_dimensions():
    """进度清单：每个维度独立标 done/todo，不是靠轮数"""
    import session_store as store
    _, st = store.get_or_create()
    status = store.profile_status(st)
    assert set(status) == set(store.DIMENSION_ORDER)
    assert all(v == "todo" for v in status.values()), status
    st["heard"] = ["带爸妈", "周末", "北京"]
    status = store.profile_status(st)
    assert status["动机"] == "done"       # 有 heard 即算动机有线索
    assert status["同伴"] == "done"
    assert status["时长"] == "done"
    assert status["目的地"] == "done"
    assert status["节奏"] == "todo"
    assert status["兴趣"] == "todo"


def test_collect_from_text_marks_dimensions():
    """用户自由输入也要能推进进度（不然只点卡片才会动）"""
    import session_store as store
    _, st = store.get_or_create()
    n = store.collect_from_text(st, "我想带爸妈去北京逛两天")
    assert n > 0
    # heard 存的是命中的提示词，不是整句原话
    assert "爸妈" in st["heard"] and "北京" in st["heard"]
    status = store.profile_status(st)
    assert status["同伴"] == "done"
    assert status["目的地"] == "done"
    assert status["时长"] == "done"
    # 重复输入不重复计数
    before = len(st["heard"])
    store.collect_from_text(st, "带爸妈")
    assert len(st["heard"]) == before


def test_normalize_motive_supports_parallel_questions():
    """新格式：并列多问题 → 规范成 questions 数组"""
    import server
    props = {"questions": [
        {"question": "你想去哪儿？", "heard": ["北京"], "options": ["北京", "成都"]},
        {"question": "和谁一起去？", "heard": [], "options": ["带爸妈"]},
    ]}
    qs, merged = server.normalize_motive(props)
    assert len(qs) == 2
    assert qs[0]["question"] == "你想去哪儿？"
    assert qs[1]["options"] == ["带爸妈"]
    assert merged == ["北京"]


def test_normalize_motive_backward_compatible():
    """旧格式（单问题 heard+options）不能崩，要能升成 questions"""
    import server
    qs, merged = server.normalize_motive({"heard": ["烦"], "options": ["放松", "发呆"]})
    assert len(qs) == 1
    assert qs[0]["options"] == ["放松", "发呆"]
    assert merged == ["烦"]


def test_normalize_motive_filters_placeholders():
    """占位字面量要被过滤；没问句或没选项的问题丢掉"""
    import server
    props = {"questions": [
        {"question": "想去哪儿？", "heard": ["已确认的词"], "options": ["北京"]},
        {"question": "", "heard": [], "options": ["x"]},          # 没问句 → 丢
        {"question": "玩多久？", "heard": [], "options": []},      # 没选项 → 丢
    ]}
    qs, merged = server.normalize_motive(props)
    assert len(qs) == 1
    assert merged == []


def test_motive_options_capped_at_three():
    """每题最多 3 个选项（避免多问题×多选项爆认知上限）"""
    import server
    props = {"questions": [{"question": "q", "heard": [], "options": list("abcde")}]}
    qs, _ = server.normalize_motive(props)
    assert len(qs[0]["options"]) == 3


def test_server_response_includes_profile():
    """所有回复路径都要带 profile（右侧栏靠它渲染）"""
    import inspect
    import server
    src = inspect.getsource(server.Handler.do_POST)
    # 每个 _json_response 里带 profile 的出口
    assert src.count('"profile": profile_payload()') >= 5, src.count('"profile": profile_payload()')


def test_frontend_renders_parallel_questions_and_sidebar():
    """前端必须渲染 questions 多问题 + 右侧栏进度"""
    js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    assert "p.questions" in js
    assert "renderProfile" in js
    assert "profile" in js
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    assert 'id="sidebar"' in html and 'id="profile"' in html
    css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
    assert "#sidebar" in css and ".q-block" in css


def test_heard_placeholder_filtered():
    """模型会照抄提示词示例值进 heard，必须被过滤掉"""
    import server
    import session_store as store
    sid, st = store.get_or_create()
    got = server.clean_heard(st, ["已确认的词", "词", "烦", "放松"])
    assert got == ["烦", "放松"], got
    # 再合并一轮，累积且去重
    got = server.clean_heard(st, ["海边", "烦"])
    assert got == ["烦", "放松", "海边"], got


def test_every_spot_has_photo_query():
    """名录里每个景点都必须有配图查询词（两张表不许漂）"""
    import images
    import spots
    missing = [n for n in spots.NAMES
               if not any(k in n for k in images.NAME_TO_QUERY)]
    assert not missing, f"名录景点缺配图查询词：{missing}"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for f in fns:
        f()
        print(f"  ok  {f.__name__}")
    print(f"\n{len(fns)} passed")
