"""来源与交叉验证前端 HTML 接线与静态资源契约测试（T013）

A 组 `test_html_wiring_*`：只读 HTML 与既有 app.js 文本，不检查静态资源文件是否存在、
不 import app.main，供后续 T016 用 `-k html_wiring` 独立运行。
B 组 `test_static_assets_*`：核对 4 个静态文件存在及 JS 端点与导出函数契约。
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WEB_CHAT_HTML = ROOT / "web" / "chat.html"
TEMPLATE_CHAT_HTML = ROOT / "app" / "templates" / "chat.html"


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _tags(html: str, tag_name: str) -> list[str]:
    """提取所有指定标签的开始标签文本（含属性，允许跨行）。"""
    return re.findall(rf"<{tag_name}\b[^>]*>", html, flags=re.IGNORECASE)


def test_html_wiring_vite_chat():
    html = _read_text(WEB_CHAT_HTML)

    assert ('id="source-evidence-panel"' in html or "id='source-evidence-panel'" in html), (
        "web/chat.html 缺少 id=\"source-evidence-panel\" 面板容器"
    )
    assert "来源与交叉验证" in html, "web/chat.html 缺少面板标题「来源与交叉验证」"

    link_tags = _tags(html, "link")
    assert any("/src/evidence.css" in tag for tag in link_tags), (
        "web/chat.html 的 <link> 未引入 /src/evidence.css"
    )

    script_tags = _tags(html, "script")
    assert any(
        'type="module"' in tag or "type='module'" in tag
        for tag in script_tags
        if 'src="/src/evidence.js"' in tag or "src='/src/evidence.js'" in tag
    ), "web/chat.html 缺少含 type=\"module\" 且指向 /src/evidence.js 的 <script>"

    assert "/src/app.js" in html, "web/chat.html 原 /src/app.js 引用被删"
    assert "/src/known-info.js" in html, "web/chat.html 原 /src/known-info.js 引用被删"


def test_html_wiring_template_chat():
    html = _read_text(TEMPLATE_CHAT_HTML)

    assert ('id="source-evidence-panel"' in html or "id='source-evidence-panel'" in html), (
        "app/templates/chat.html 缺少 id=\"source-evidence-panel\" 面板容器"
    )
    assert "来源与交叉验证" in html, "app/templates/chat.html 缺少面板标题「来源与交叉验证」"

    link_tags = _tags(html, "link")
    assert any("/static/evidence.css?v={{ ASSET_V }}" in tag for tag in link_tags), (
        "app/templates/chat.html 的 <link> 未引入带 ASSET_V 的 /static/evidence.css"
    )

    script_tags = _tags(html, "script")
    assert any(
        re.search(r"src\s*=\s*['\"]/static/evidence\.js\?v=\{\{\s*ASSET_V\s*\}\}['\"]", tag)
        for tag in script_tags
    ), "app/templates/chat.html 缺少 /static/evidence.js?v={{ ASSET_V }} 的 <script> 标签"

    assert "/static/app.js?v={{ ASSET_V }}" in html, (
        "app/templates/chat.html 原 /static/app.js?v={{ ASSET_V }} 引用被删"
    )
    assert "/static/known-info.js?v={{ ASSET_V }}" in html, (
        "app/templates/chat.html 原 /static/known-info.js?v={{ ASSET_V }} 引用被删"
    )


def test_html_wiring_app_js_untouched_and_no_extra_panel_in_app():
    for rel in ("web/src/app.js", "app/static/app.js"):
        text = _read_text(ROOT / rel)
        assert "source-evidence-panel" not in text, (
            f"{rel} 不应包含 source-evidence-panel（本契约约定不改 app.js）"
        )


def test_static_assets_files_exist():
    for rel in (
        "web/src/evidence.js",
        "app/static/evidence.js",
        "web/src/evidence.css",
        "app/static/evidence.css",
    ):
        path = ROOT / rel
        assert path.is_file(), f"静态文件不存在：{rel}"
        assert path.stat().st_size > 0 and _read_text(path).strip(), f"静态文件为空：{rel}"


def test_static_assets_js_endpoint_and_exports():
    for rel in ("web/src/evidence.js", "app/static/evidence.js"):
        text = _read_text(ROOT / rel)
        assert "/api/evidence" in text, f"{rel} 未包含请求端点 /api/evidence"

    web_js = _read_text(ROOT / "web/src/evidence.js")
    assert "export" in web_js, "web/src/evidence.js 缺少 export"
    for name in ("escapeHtml", "safeUrl", "renderDimensionGroup"):
        assert name in web_js, f"web/src/evidence.js 缺少函数名 {name}"
