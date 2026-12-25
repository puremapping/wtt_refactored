"""008 来源检索（联网查询区）前端静态契约测试（T010，先行使然红灯）

只读文件文本，不 import 前端、不 import app、不发起任何网络/LLM 调用。
断言依据 `specs/008-source-search/contracts/evidence-search-contracts.md` K6/K7：

  A. 双路径 JS（`web/src/evidence.js`、`app/static/evidence.js`）均含联网端点字面量与
     纯函数标识符 `credibilityLabel` / `renderOnlineCitation` / `renderOnlineResults`。
  B. `web/src/evidence.js` 以 `export` 暴露上述函数（供 `web/tests/evidence-search.test.js` 导入）。
  C. 两份 `app.js` 不含 `source-evidence-panel`（007 契约：不改 app.js）。
  D. `web/chat.html`、`app/templates/chat.html`、`web/src/style.css` 不含 008 新增标识
     （`ev-online-`、`联网查最新来源`），联网区由 evidence.js 承载。
  E. 7 个入口页面集合不变、无新增页面入口。

注：为满足 T010「当前全 failed、实现后转绿」的先行红灯要求，每条守门用例都附带
一条 008 新增标识的正向断言（标识符当前缺失即失败），守门断言（不含/不变）本身
在实现前后都成立。
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WEB_EVIDENCE_JS = "web/src/evidence.js"
APP_EVIDENCE_JS = "app/static/evidence.js"
APP_JS_FILES = ("web/src/app.js", "app/static/app.js")
HTML_AND_CSS_FILES = (
    "web/chat.html",
    "app/templates/chat.html",
    "web/src/style.css",
)

# 7 个入口页面（与 tests/test_frontend_contract.py 的契约清单一致）
EXPECTED_ENTRIES = {
    "index.html",
    "chat.html",
    "me.html",
    "login.html",
    "console.html",
    "console-denied.html",
    "admin.html",
}

ONLINE_ENDPOINTS = (
    "/api/evidence/search",
    "/api/evidence/online-import",
)
ONLINE_FUNCTIONS = (
    "credibilityLabel",
    "renderOnlineCitation",
    "renderOnlineResults",
)
# 008 新增前端标识（不得出现在 chat.html / style.css 中）
FORBIDDEN_008_MARKERS = (
    "ev-online-",
    "联网查最新来源",
)


def _read_text(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _exported(text: str, name: str) -> bool:
    """判断 ESM 文本是否导出某名字（export function/const 或 export { ... }）。"""
    direct = rf"\bexport\s+(?:async\s+)?(?:function|const|let|var|class)\s+{re.escape(name)}\b"
    if re.search(direct, text):
        return True
    for block in re.findall(r"\bexport\s*\{([^}]*)\}", text, flags=re.S):
        for part in block.split(","):
            alias = part.split(" as ")[-1].strip()
            if alias == name:
                return True
    return False


# ── A. 双路径 JS 均含联网端点 ──


def test_dual_evidence_js_contains_online_endpoints():
    for rel in (WEB_EVIDENCE_JS, APP_EVIDENCE_JS):
        text = _read_text(rel)
        for endpoint in ONLINE_ENDPOINTS:
            assert endpoint in text, f"{rel} 未包含联网端点字面量 {endpoint}"


# ── A. 双路径 JS 均含联网渲染函数标识符 ──


def test_dual_evidence_js_contains_online_function_identifiers():
    for rel in (WEB_EVIDENCE_JS, APP_EVIDENCE_JS):
        text = _read_text(rel)
        for name in ONLINE_FUNCTIONS:
            assert name in text, f"{rel} 未包含联网渲染函数标识符 {name}"


# ── B. web/src/evidence.js 导出联网函数 ──


def test_web_evidence_js_exports_online_functions():
    text = _read_text(WEB_EVIDENCE_JS)
    for name in ONLINE_FUNCTIONS:
        assert _exported(text, name), (
            f"{WEB_EVIDENCE_JS} 未以 export 暴露 {name}（供 web/tests/evidence-search.test.js 导入）"
        )


# ── C. app.js 保持 007 契约不动（不含 source-evidence-panel） ──


def test_app_js_untouched_and_online_panel_owned_by_evidence_js():
    for rel in APP_JS_FILES:
        text = _read_text(rel)
        assert "source-evidence-panel" not in text, (
            f"{rel} 不应包含 source-evidence-panel（007 契约：不改 app.js）"
        )
    # 联网区渲染逻辑必须落在 evidence.js（双路径），而非 app.js
    for rel in (WEB_EVIDENCE_JS, APP_EVIDENCE_JS):
        text = _read_text(rel)
        assert "renderOnlineCitation" in text, (
            f"{rel} 未承载联网结果渲染（缺 renderOnlineCitation）"
        )
        assert "renderOnlineResults" in text, (
            f"{rel} 未承载联网结果渲染（缺 renderOnlineResults）"
        )


# ── D. chat.html / style.css 不含 008 新增标识 ──


def test_chat_html_and_style_contain_no_008_markers():
    for rel in HTML_AND_CSS_FILES:
        text = _read_text(rel)
        for marker in FORBIDDEN_008_MARKERS:
            assert marker not in text, (
                f"{rel} 不应包含 008 新增标识 {marker}（008 契约：不改 chat.html / style.css）"
            )
    # 008 联网区标识由 evidence.js 生成（双路径一致）
    for rel in (WEB_EVIDENCE_JS, APP_EVIDENCE_JS):
        text = _read_text(rel)
        assert "credibilityLabel" in text, (
            f"{rel} 未承载联网区可信度标签函数 credibilityLabel"
        )


# ── E. 7 个入口页面不变、无新增页面入口 ──


def test_seven_entry_pages_unchanged_and_no_new_entry():
    actual = {p.name for p in (ROOT / "web").glob("*.html")}
    assert actual == EXPECTED_ENTRIES, (
        f"web/*.html 入口集合变化：多出 {sorted(actual - EXPECTED_ENTRIES)}，"
        f"缺少 {sorted(EXPECTED_ENTRIES - actual)}"
    )
    for name in sorted(EXPECTED_ENTRIES):
        path = ROOT / "web" / name
        assert path.is_file(), f"入口页面缺失：web/{name}"
        assert path.stat().st_size > 0, f"入口页面为空：web/{name}"
    assert (ROOT / "app" / "templates" / "chat.html").is_file(), (
        "app/templates/chat.html 缺失（Jinja2 回落路径入口）"
    )
    # 联网端点字面量落在 evidence.js，而不是新增页面入口
    for rel in (WEB_EVIDENCE_JS, APP_EVIDENCE_JS):
        text = _read_text(rel)
        assert "/api/evidence/search" in text, (
            f"{rel} 未包含 /api/evidence/search（联网区应挂在既有 chat 面板内）"
        )


# ── F. T017（US4 / 契约 K8.4）：/api/chat 响应后的前端事件联动 ──
#
# 契约 K8.4：两份 app.js 收到 /api/chat 响应后各加 1 行
#   window.dispatchEvent(new CustomEvent('wtt:chat-result', { detail: d }));
# （1 行级 additive，不得加其他逻辑、不得含 source-evidence-panel）；
# 两份 evidence.js 挂载 window.addEventListener('wtt:chat-result', ...)，
# 并用纯函数 extractChatSearchQuery(detail) 取出 web_search 的 query。
# 追加时点：事件与函数尚未实现 → 本组用例预期红灯（先行红灯），实现后转绿。

CHAT_RESULT_EVENT = "wtt:chat-result"
CHAT_QUERY_EXTRACTOR = "extractChatSearchQuery"


def test_chat_event_app_js_dispatches_wtt_chat_result_exactly_once():
    """两份 app.js 均含 wtt:chat-result，且出现次数 == 1（1 行级 additive 派发）。"""
    for rel in APP_JS_FILES:
        text = _read_text(rel)
        count = text.count(CHAT_RESULT_EVENT)
        assert count == 1, (
            f"{rel} 应恰好含 1 处 {CHAT_RESULT_EVENT}（K8.4：仅 1 行派发），实际 {count} 处"
        )


def test_chat_event_app_js_still_has_no_source_evidence_panel():
    """加了派发行后，两份 app.js 仍不含 source-evidence-panel（007 契约不破）。"""
    for rel in APP_JS_FILES:
        text = _read_text(rel)
        assert "source-evidence-panel" not in text, (
            f"{rel} 不应包含 source-evidence-panel（007 契约：联网区归 evidence.js）"
        )


def test_chat_event_evidence_js_listens_wtt_chat_result():
    """两份 evidence.js 均监听 wtt:chat-result 事件。"""
    for rel in (WEB_EVIDENCE_JS, APP_EVIDENCE_JS):
        text = _read_text(rel)
        assert CHAT_RESULT_EVENT in text, (
            f"{rel} 未包含 {CHAT_RESULT_EVENT}（K8.4：evidence.js 需监听该事件）"
        )


def test_chat_event_evidence_js_exposes_query_extractor():
    """两份 evidence.js 均含纯函数 extractChatSearchQuery(detail)。"""
    for rel in (WEB_EVIDENCE_JS, APP_EVIDENCE_JS):
        text = _read_text(rel)
        assert CHAT_QUERY_EXTRACTOR in text, (
            f"{rel} 未包含 {CHAT_QUERY_EXTRACTOR}（K8.4：抽出纯函数供 Node 测试）"
        )
