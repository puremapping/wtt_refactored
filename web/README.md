# web/ — 前端

Vite 构建的多页应用（MPA）。一个 HTML 一个入口，URL 结构与旧版 Jinja2 页面完全一致：
`/`、`/chat`、`/me`、`/login`、`/console`、`/console-denied`、`/admin`。

## 怎么跑

```bash
# 首次 / 依赖变更
pnpm install

# 开发（热更新）
pnpm dev                      # http://127.0.0.1:5173
                              # /api 自动代理到后端 8100，cookie 同源

# 生产构建
pnpm build                    # → web/dist/
                              # 重启后端后由 FastAPI 托管，单进程同源
```

⚠️ 后端要另起：`cd .. && .venv/Scripts/python.exe -m uvicorn app.main:app --port 8100`。
两个终端分别跑后端和前端。

## 目录

```
web/
├── index.html  chat.html  me.html  login.html
├── console.html  console-denied.html  admin.html   ← 7 个页面入口
├── src/                                            ← js / css 源码
│   ├── app.js  browse.js  me.js  login.js  console.js
│   └── style.css  browse.css  me.css  login.css  console.css
├── vite.config.js  ← 代理、clean-url 重写、MPA 入口声明
└── dist/           ← 构建产物（gitignore，不提交）
```

## 加一个新页面

1. 在 `web/` 下新建 `xxx.html`，引用 `<script type="module" src="/src/xxx.js">`
2. 在 `vite.config.js` 的 `pages` 数组里加 `'xxx'`
3. 在后端 `app/routers/pages.py` 加一条路由 → `_serve(request, "xxx.html")`
4. 跑 `pnpm build`，确认 `dist/xxx.html` 生成

⚠️ 页面文件名是**前后端契约**，见 `tests/test_frontend_contract.py`。
少一个文件测试会失败——这是防止新旧前端混用的机制。

## 数据与身份

- 业务数据全部走 `fetch('/api/...')`，契约由 `tests/baseline/openapi-baseline.json` 钉住
- 登录用 HttpOnly cookie，所有 fetch 都带 `credentials: 'include'`
- `console.html` 的机构名/昵称由 `console.js` 请求 `/api/auth/me` 填充
- `/console` 的权限判定在**服务端**（前端判断只是体验，不是安全边界）

## 换掉整个前端

后端读的构建产物目录由环境变量 `WTT_FRONTEND_DIST` 决定，默认 `web/dist`。
新前端只要产出那 7 个入口 + `assets/`，把环境变量指向它，后端代码零改动。
详见项目根 `CONTRIBUTING.md`「换前端（可插拔）」。
