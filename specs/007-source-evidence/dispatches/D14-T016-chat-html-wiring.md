# Dispatch D14：T016 两份 `chat.html` 来源面板接线（additive）

- **状态**：已批准（人于 2026-12-25「批准全部」）
- **覆盖 tasks.md**：T016（与并行 D12/D13 写域互斥）
- **目标**：在 Vite 与模板回落两份 `chat.html` 中按 K6 加入来源面板容器和对应 CSS/JS 引用，不动其他内容。

## 必读输入（只读）

- `specs/007-source-evidence/contracts/evidence-contracts.md`（K6 DOM 与资源挂载节）
- `tests/test_evidence_frontend.py`（`html_wiring` 组断言细节）
- `web/chat.html`、`app/templates/chat.html`（现有结构，对齐 known-info 接线风格）

## 写域（只允许修改这 2 个文件）

1. `web/chat.html`（additive）
2. `app/templates/chat.html`（additive）

禁止改 `app.js`、任何 JS/CSS 文件、测试或 baseline；不重命名/删除现有 script/link/DOM 容器；不 `git add/commit/push`。

## 修改内容

- `web/chat.html`：
  - `<head>` 中 `/src/known-info.css` 行下加 `<link rel="stylesheet" href="/src/evidence.css">`；
  - `<aside class="side-pane" id="trip">` 内 `known-info-block` 块结束 `</div>` 之后（或已知清单块后、画像块前）加：
    ```html
    <div class="side-block evidence-block">
      <h3>来源与交叉验证</h3>
      <div id="source-evidence-panel" class="source-evidence-panel">
        <div class="empty">暂无来源记录</div>
      </div>
    </div>
    ```
  - `<script type="module" src="/src/known-info.js"></script>` 后加 `<script type="module" src="/src/evidence.js"></script>`（保持 `/src/app.js` 引用仍在）。
- `app/templates/chat.html`：
  - `<head>` 中 `known-info.css` 行下加 `<link rel="stylesheet" href="/static/evidence.css?v={{ ASSET_V }}">`；
  - `<aside class="side-pane">` 内同样位置加同样的 `evidence-block` 容器（含 `id="source-evidence-panel"` 与标题「来源与交叉验证」）；
  - `/static/known-info.js` 引用后加 `<script src="/static/evidence.js?v={{ ASSET_V }}"></script>`（保留原 `known-info-mock.js` 条件块与 `app.js` 不动）。

## 可机检验收判据

- 只改上述 2 个 HTML 文件；`html_wiring` 测试全过。
- 验证本任务时**只跑 `-k html_wiring`**（不跑 `static_assets` 组，因为静态文件可能正由并行 D13 创建中，避免竞态误报）；`static_assets` 组全绿在汇合后由后续契约/Polish 验证确认。

## 验证命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_evidence_frontend.py -k html_wiring -o addopts="" -q
git diff --name-only
```

## 体量估计

约 6 分钟：两份 HTML 各 3 处小插入 + 一条定向 pytest 命令。

## 回报格式

结论 → 证据路径（两份 HTML diff 摘要 + `-k html_wiring` 通过数） → 下一步建议。
