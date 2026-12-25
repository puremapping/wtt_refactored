"""009 信源反馈（防茧房）前端静态契约测试（T012，先行红灯）

只读文件文本，不 import 前端、不 import app、不发起任何网络/LLM 调用。
断言依据 `specs/009-source-feedback/contracts/evidence-feedback-contracts.md` K6/K7：

  A. 双路径 JS（`web/src/evidence.js`、`app/static/evidence.js`）均含 3 个反馈端点
     字面量（`/api/evidence/feedback`、`/api/evidence/feedback/reset`、
     `/api/evidence/priorities`）与请求头名 `X-Feedback-Anon-Id`。
  B. 双路径 JS 均含 6 个纯函数/渲染标识符 `sourceKeyFromCitation`、
     `sortCitationsByWeight`、`preferenceLabel`、`timeBasisLabel`、`onlineTimeLabel`、
     `renderFeedbackControls`，以及 localStorage 键 `wtt_feedback_anon_id` 与
     渲染/事件委托标识 `data-fb-action`。
  C. `web/src/evidence.js` 以 `export` 暴露上述 6 个函数（供 Node 测试导入）。
  D. 两份 `app.js` 不含 `ev-fb-`、`/api/evidence/feedback`，且仍不含
     `source-evidence-panel`（007 契约不破：反馈控件归 evidence.js）。
  E. `web/chat.html`、`app/templates/chat.html`、`web/src/style.css` 不含 `ev-fb-`
     与 `/api/evidence/feedback`。
  F. 7 个入口页面集合不变、无新增页面入口。

注：沿用 008 T010 的做法——为满足 T012「当前全 failed、实现后转绿」的先行红灯要求，
每条守门用例都附带一条 009 新增标识的正向断言（标识符当前缺失即失败），守门断言
（不含/不变）本身在实现前后都成立。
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

FEEDBACK_ENDPOINTS = (
    "/api/evidence/feedback",
    "/api/evidence/feedback/reset",
    "/api/evidence/priorities",
)
FEEDBACK_HEADER = "X-Feedback-Anon-Id"
FEEDBACK_FUNCTIONS = (
    "sourceKeyFromCitation",
    "sortCitationsByWeight",
    "preferenceLabel",
    "timeBasisLabel",
    "onlineTimeLabel",
    "renderFeedbackControls",
)
# localStorage 键与渲染/事件委托标识
FEEDBACK_MARKERS = (
    "wtt_feedback_anon_id",
    "data-fb-action",
)
# 009 新增前端标识（不得出现在 app.js / chat.html / style.css 中）
FORBIDDEN_009_MARKERS = (
    "ev-fb-",
    "/api/evidence/feedback",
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


# ── A. 双路径 JS 均含反馈端点与匿名头名 ──


def test_dual_evidence_js_contains_feedback_endpoints_and_header():
    for rel in (WEB_EVIDENCE_JS, APP_EVIDENCE_JS):
        text = _read_text(rel)
        for endpoint in FEEDBACK_ENDPOINTS:
            assert endpoint in text, f"{rel} 未包含反馈端点字面量 {endpoint}"
        assert FEEDBACK_HEADER in text, (
            f"{rel} 未包含匿名标识请求头名 {FEEDBACK_HEADER}（K1/K6）"
        )


# ── B. 双路径 JS 均含 6 个反馈函数标识符 + 键/委托标识 ──


def test_dual_evidence_js_contains_feedback_function_identifiers():
    for rel in (WEB_EVIDENCE_JS, APP_EVIDENCE_JS):
        text = _read_text(rel)
        for name in FEEDBACK_FUNCTIONS:
            assert name in text, f"{rel} 未包含反馈函数标识符 {name}"
        for marker in FEEDBACK_MARKERS:
            assert marker in text, f"{rel} 未包含反馈标识 {marker}"


# ── C. web/src/evidence.js 导出 6 个反馈函数 ──


def test_web_evidence_js_exports_feedback_functions():
    text = _read_text(WEB_EVIDENCE_JS)
    for name in FEEDBACK_FUNCTIONS:
        assert _exported(text, name), (
            f"{WEB_EVIDENCE_JS} 未以 export 暴露 {name}（K6：供 Node 测试导入）"
        )


# ── D. app.js 保持 007 契约不动，反馈控件归 evidence.js ──


def test_app_js_untouched_and_feedback_controls_owned_by_evidence_js():
    for rel in APP_JS_FILES:
        text = _read_text(rel)
        for marker in FORBIDDEN_009_MARKERS:
            assert marker not in text, (
                f"{rel} 不应包含 009 新增标识 {marker}（K6：不改 app.js）"
            )
        assert "source-evidence-panel" not in text, (
            f"{rel} 不应包含 source-evidence-panel（007 契约：不改 app.js）"
        )
    # 反馈控件渲染逻辑必须落在 evidence.js（双路径），而非 app.js
    for rel in (WEB_EVIDENCE_JS, APP_EVIDENCE_JS):
        text = _read_text(rel)
        assert "renderFeedbackControls" in text, (
            f"{rel} 未承载反馈控件渲染（缺 renderFeedbackControls）"
        )


# ── E. chat.html / style.css 不含 009 新增标识 ──


def test_chat_html_and_style_contain_no_009_markers():
    for rel in HTML_AND_CSS_FILES:
        text = _read_text(rel)
        for marker in FORBIDDEN_009_MARKERS:
            assert marker not in text, (
                f"{rel} 不应包含 009 新增标识 {marker}（K6：不改 chat.html / style.css）"
            )
    # 009 反馈控件标识由 evidence.js 生成（双路径一致）
    for rel in (WEB_EVIDENCE_JS, APP_EVIDENCE_JS):
        text = _read_text(rel)
        assert "data-fb-action" in text, (
            f"{rel} 未承载反馈控件委托标识 data-fb-action"
        )


# ── F. 7 个入口页面不变、无新增页面入口 ──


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
    # 反馈端点字面量落在 evidence.js，而不是新增页面入口
    for rel in (WEB_EVIDENCE_JS, APP_EVIDENCE_JS):
        text = _read_text(rel)
        assert "/api/evidence/priorities" in text, (
            f"{rel} 未包含 /api/evidence/priorities（优先级区应挂在既有 chat 面板内）"
        )
