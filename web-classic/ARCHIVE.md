# web-classic/ — 原版前端存档

> ## ⚠️ 暂时归档（2026-12-28）
>
> 本目录已正式定性为**暂时归档的历史快照**，仅作历史对照，**不参与活跃开发与 CI**（不参与构建与 CI 流程），也不再维护本目录源码。
> 保留目录与源码（不删、不移动，git 历史与 A/B 切换能力保留）；若需要使用旧版，请从 git 历史（`c816334`）检出重建。
> 下文「为什么有这份」「怎么切换到原版」等 A/B 切换说明仅作为历史记录保留，不代表当前仍支持或维护该切换流程。

这是 `web/` 在 PR #1 合并**之前**的完整副本（2026-12-03 的 main，commit `c816334`）。

## 为什么有这份

PR #1 把 `web/` 改成了新版发现页（精选路线、AI 配图、手机端行程切换）。改动是增量式的、质量也好，但**合并后 `web/` 就是新版了**，原版不再有独立工作区。

本目录保留原版，使两套前端能**并存、随时切换**，而不是在 git 历史里翻旧 commit。

## 怎么切换到原版

```bash
# 1. 构建存档的旧版（首次或改动后）
cd web-classic
pnpm install                 # 需要独立依赖时；也可软链 web/node_modules
node node_modules/vite/bin/vite.js build    # → web-classic/dist/

# 2. 起后端时指向它
cd ..
WTT_FRONTEND_DIST=web-classic/dist \
  .venv/Scripts/python.exe -m uvicorn app.main:app --port 8100
```

不设 `WTT_FRONTEND_DIST` 时，后端默认读 `web/dist`（新版）。两套可用不同端口同时跑，做 A/B 对比。

## 约束

- **这是存档，不是活跃开发目录**。日常前端开发在 `web/`；这里只在需要对照原版时构建和启动。
- 页面文件名契约与 `web/` 相同（7 个入口 + `assets/`），由 `tests/test_frontend_contract.py` 守着。
- `node_modules/` 和 `dist/` 都 gitignore，仓库只存源码。
- 本目录里的 `README.md`、`vite.config.js` 是复制来的原文，描述的是 `web/`；以本文件为准。
