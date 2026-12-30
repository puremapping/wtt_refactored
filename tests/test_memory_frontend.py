"""010 长期记忆前端静态契约测试（T012，N2 甲：只维护 web/ 一套；AUTO-2 方案甲）

只读文件文本，不 import 前端、不 import app、不发起任何网络/LLM 调用。
断言依据 `specs/010-memory-candidates/data-model.md` §7.2 与 contracts K6，
以及 N2 甲 / AUTO-2 对齐结论：只维护 `web/` Vite 一套，回落目录已回退/删除，
面板不再手填会话 ID，改为自动展示候选与记忆 + 自动提取开关。

正向断言（仅 web/ 一套）：
  1. `web/me.html` 含 `data-pane="longterm"` tab 与固定属性顺序的
     `<section id="pane-longterm" class="pane hidden">`。
  2. `web/me.html` 含固定节点 ID（含 `ltm-auto-extract` 开关，不含手填会话 ID/提取按钮）。
  3. `web/me.html` 含 `/src/memory-panel.css` / `/src/memory-panel.js` 引用，
     且 script 位于 `me.js` script 之后。
  4. 2 个新前端文件（`web/src/memory-panel.js` / `web/src/memory-panel.css`）存在且非空。
  5. `web/src/memory-panel.js` 以 `export` 导出 6 个纯函数（含 XSS 转义纯函数）。
  6. `web/src/memory-panel.js` 含 `/api/memories`、`/api/memories/candidates`、
     `/api/memories/auto-extract` 端点字面量，不含 POST 提取候选；`web/src/memory-panel.css`
     含 `.ltm-`。

守卫断言：
  7. 禁改 JS/CSS 不含 `memory-panel` / `ltm-`。
  8. `web/*.html` 恰为原 7 个入口文件名；`web/dist` 7 入口与 `assets/` 契约齐全。
  9. 真实 `data/wtt.db` 不存在（零落盘守卫）。
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ME_HTML = "web/me.html"

LTM_NODE_IDS = (
    "ltm-candidates",
    "ltm-list",
    "ltm-auto-extract",
    "ltm-btn-clear-all",
    "ltm-msg",
)

NEW_FRONTEND_FILES = (
    "web/src/memory-panel.js",
    "web/src/memory-panel.css",
)

LTM_EXPORTED_FUNCTIONS = (
    "escapeHtml",
    "memoryFieldLabel",
    "formatProvenance",
    "renderMemoryItem",
    "renderCandidateItem",
    "parseMemoryInputValue",
)

EXPECTED_ENTRIES = {
    "index.html",
    "chat.html",
    "me.html",
    "login.html",
    "console.html",
    "console-denied.html",
    "admin.html",
}


OLD_DOUBLE_PATH_DIRS = (
    "app/static",
    "app/templates",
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


# ── 1. 长期记忆 tab 与 pane section（固定属性顺序） ──


def test_me_html_tab_and_longterm_section():
    html = _read_text(ME_HTML)
    assert 'data-pane="longterm"' in html, f'{ME_HTML} 缺少 data-pane="longterm" tab'
    assert 'id="pane-longterm" class="pane hidden"' in html, (
        f'{ME_HTML} 缺少固定属性顺序的 section：id="pane-longterm" class="pane hidden"'
    )
    assert '<section id="pane-longterm" class="pane hidden">' in html, (
        f'{ME_HTML} 缺少精确 <section id="pane-longterm" class="pane hidden"> 标签'
    )


# ── 2. 固定节点 ID ──


def test_me_html_fixed_node_ids():
    html = _read_text(ME_HTML)
    for node_id in LTM_NODE_IDS:
        assert f'id="{node_id}"' in html, f'{ME_HTML} 缺少固定节点 id="{node_id}"'
    assert 'id="ltm-auto-extract" type="checkbox"' in html, (
        f'{ME_HTML} 缺少自动提取 checkbox 控件'
    )
    assert '对话后自动整理长期记忆候选' in html, f'{ME_HTML} 缺少自动提取开关标签文案'
    hint_match = re.search(r'<p class="ltm-auto-hint">([^<]+)</p>', html)
    assert hint_match, f'{ME_HTML} 缺少唯一常驻提示节点 ltm-auto-hint'
    hint = hint_match.group(1)
    assert '自动' in hint and '确认后' in hint, (
        f'{ME_HTML} 的 ltm-auto-hint 应含「自动」与「确认后」关键语义：{hint}'
    )
    assert '对话后系统会自动整理偏好候选' in hint, 'ltm-auto-hint 应说明默认开启的自动整理'
    assert '只有你点确认或编辑确认后才会记入长期记忆' in hint, 'ltm-auto-hint 应明确确认后才生效'
    assert html.count(hint) == 1, f'{ME_HTML} 常驻提示文案重复出现，应只保留唯一节点：{hint}'
    for removed in ("ltm-session-input", "ltm-btn-extract"):
        assert removed not in html, f'{ME_HTML} 不应再包含手填会话 ID/提取按钮 {removed}'
    js = _read_text("web/src/memory-panel.js")
    for removed in ("ltm-session-input", "ltm-btn-extract"):
        assert removed not in js, f'web/src/memory-panel.js 不应再包含 {removed}'


# ── 3. CSS/JS 引用与 script 顺序 ──


def test_me_html_refs_and_script_order():
    vite_html = _read_text(ME_HTML)
    assert '<link rel="stylesheet" href="/src/memory-panel.css">' in vite_html
    assert '<script type="module" src="/src/memory-panel.js"></script>' in vite_html
    assert vite_html.index('href="/src/memory-panel.css"') > vite_html.index('href="/src/me.css"')
    assert vite_html.index('src="/src/memory-panel.js"') > vite_html.index('src="/src/me.js"'), (
        f"{ME_HTML} 的 memory-panel.js script 必须在 me.js script 之后"
    )


# ── 4. 2 个新前端文件存在且非空 ──


def test_web_frontend_files_exist_and_nonempty():
    for rel in NEW_FRONTEND_FILES:
        path = ROOT / rel
        assert path.is_file(), f"新前端文件不存在：{rel}"
        assert path.stat().st_size > 0, f"新前端文件为空：{rel}"
        assert _read_text(rel).strip(), f"新前端文件内容全为空白：{rel}"


# ── 5. web/src/memory-panel.js 导出 6 个纯函数 ──


def test_web_memory_panel_exports_six_functions():
    rel = "web/src/memory-panel.js"
    text = _read_text(rel)
    for name in LTM_EXPORTED_FUNCTIONS:
        assert _exported(text, name), f"{rel} 未以 export 暴露纯函数 {name}（K6）"


# ── 6. web 单路径 JS 端点与 CSS 前缀 ──


def test_memory_panel_js_endpoints_and_css_prefix():
    js = _read_text("web/src/memory-panel.js")
    for endpoint in ("/api/memories", "/api/memories/candidates", "/api/memories/auto-extract"):
        assert endpoint in js, f"web/src/memory-panel.js 未包含端点字面量 {endpoint}"
    assert "escapeHtml" in js, "web/src/memory-panel.js 未包含 XSS 转义函数 escapeHtml"
    assert "api('/api/memories/candidates', {" not in js, (
        "web/src/memory-panel.js 不应再 POST /api/memories/candidates 触发提取"
    )
    css = _read_text("web/src/memory-panel.css")
    assert ".ltm-" in css, "web/src/memory-panel.css 未包含 .ltm- 前缀样式"


# ── 7. 守卫：禁改 JS/CSS 不含新标识 ──


def test_guard_untouched_js_css_no_ltm_markers():
    for rel in ("web/src/me.js", "app/static/me.js", "web/src/me.css", "app/static/me.css"):
        text = _read_text(rel)
        assert "memory-panel" not in text, f"{rel} 不应包含 memory-panel（禁改文件）"
        assert "ltm-" not in text, f"{rel} 不应包含 ltm-（禁改文件）"
    # 014 已把画像面板合法集成进 web/src/app.js（import ./memory-panel.js），
    # 原「web/src/app.js 不得含 memory-panel」前提过时；防双路径目标不变：
    # 旧双路径目录 app/static/ 与 app/templates/ 不得重新出现 memory-panel 引用或文件。
    for old_dir in OLD_DOUBLE_PATH_DIRS:
        base = ROOT / old_dir
        assert base.is_dir(), f"旧双路径目录不存在：{old_dir}"
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            relpath = path.relative_to(ROOT).as_posix()
            assert "memory-panel" not in path.name, (
                f"{relpath} 不应存在 memory-panel 文件（防双路径）"
            )
            data = path.read_bytes()
            assert b"memory-panel" not in data, (
                f"{relpath} 不应包含 memory-panel 引用（防双路径）"
            )
    assert ".ltm-" not in _read_text("web/src/style.css"), "web/src/style.css 不应包含 .ltm-"


# ── 8. 守卫：7 个入口页面集合与 web/dist assets/ 契约不变 ──


def test_guard_seven_entry_html_unchanged():
    actual = {p.name for p in (ROOT / "web").glob("*.html")}
    assert actual == EXPECTED_ENTRIES, (
        f"web/*.html 入口集合变化：多出 {sorted(actual - EXPECTED_ENTRIES)}，"
        f"缺少 {sorted(EXPECTED_ENTRIES - actual)}"
    )
    dist = ROOT / "web" / "dist"
    if (dist / "me.html").is_file():
        dist_entries = {p.name for p in dist.glob("*.html")}
        assert dist_entries == EXPECTED_ENTRIES, f"web/dist 入口集合变化：{sorted(dist_entries ^ EXPECTED_ENTRIES)}"
        assert (dist / "assets").is_dir(), "web/dist/assets 目录缺失"
        dist_me = (dist / "me.html").read_text(encoding="utf-8")
        assert "pane-longterm" in dist_me, "web/dist/me.html 缺少 pane-longterm"
        assert "ltm-auto-extract" in dist_me, "web/dist/me.html 缺少 ltm-auto-extract"
        assert "ltm-session-input" not in dist_me and "ltm-btn-extract" not in dist_me, (
            "web/dist/me.html 不应包含手填会话 ID/提取按钮"
        )
        scripts = " ".join(re.findall(r'<script[^>]+src="([^"]+)"', dist_me))
        assert "assets/" in scripts, "web/dist/me.html 未引用 assets/ 下的构建产物"
        bundles = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in (dist / "assets").glob("*.js"))
        for endpoint in ("/api/memories", "/api/memories/candidates", "/api/memories/auto-extract"):
            assert endpoint in bundles, f"web/dist/assets 构建产物未命中 {endpoint}"
        assert "ltm-session-input" not in bundles and "ltm-btn-extract" not in bundles, (
            "web/dist/assets 构建产物不应包含手填会话 ID/提取按钮标识"
        )


# ── 9. 真实 data/wtt.db 不存在 ──


def test_real_data_wtt_db_absent():
    assert not (ROOT / "data" / "wtt.db").exists(), "真实 data/wtt.db 不应存在"
