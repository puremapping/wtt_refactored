# Quickstart: 前端呈现与体验收口（014）

> Phase 1 输出。本指南给出可运行的验证路径，证明 014 的呈现层达到 [spec.md](./spec.md) 的成功标准；字段与接缝见 [contracts/frontend-presentation-contracts.md](./contracts/frontend-presentation-contracts.md) 与 [data-model.md](./data-model.md)。不含实现代码。

## 前置准备

1. 在项目根目录确认 Python 3.13+ 虚拟环境 `.venv`、Node 与 pnpm 可用；依赖以 `uv.lock` 与 `web/pnpm-lock.yaml` 为准。
2. 已有 8010 演示服务（隔离演示库）可直接用于界面体验；若需重启，按既有 Temp 无窗口启动脚本执行，不创建主工作区 `data/wtt.db`，不修改 `.env`。
3. 默认自动化回归零真实模型调用、零真实外部服务配额消耗；人工验收使用真实模型时不预设台词、步骤与预期结果，只把环境就绪与待测能力说清，事后按实际交互与日志如实查证解释。
4. 自动记录总闸与高德精准路线默认关闭；真实照片、底图、字体与视频内容在授权前不接入。

## 验证路径

### 1. 契约与构建守门

- 命令：`pnpm --dir web build`、`node --test web/tests/*.test.js`、`.venv/Scripts/python.exe -m pytest tests/test_frontend_contract.py tests/test_openapi_contract.py -q`
- 预期：构建 exit 0；前端单测全绿；7 入口文件名契约与 `assets/` 保持，OpenAPI 53 路径（013 已同步）无破坏性变化。

### 2. 缺陷与视觉定向检查

- 按 12-28 前端只读审查清单逐项复测 2 严重、4 中等、3 轻微缺陷；对全站页面检查旧蓝旧灰生效规则与键盘聚焦样式。
- 预期：连续重试不重复发消息；清单 GET 非超时错误不吞、不清 expired；旧蓝 hover、旧灰与独立 `:root` 0 处生效；键盘聚焦可见。

### 3. 交互呈现定向验证

- 按 `contracts/frontend-presentation-contracts.md` §2–§5 分别核对：行程生成/重新生成入口、拖拽改序与请示确认、非任务式聊天、画像局部编辑与开关状态、位置输入/清空、雨天备选预览采纳、出处并列与视频外链、机构首次授权与拒绝零外发。
- 预期：所有控件真实触发对应后端动作，不显示无效果控件；总闸关闭时如实显示；拒绝机构后零外发且不重复弹窗。

### 4. 离线全量回归

- 命令：`.venv/Scripts/python.exe -m pytest tests/ products/miniapp/mvp/tests/ -o addopts="" -q`（严格隔离环境按 FULL-1 守卫规范，精确放行测试自身本机回环）。
- 预期：0 failed、0 skipped；主工作区 `data/wtt.db` 不存在；`.env` 未改动。出现新增失败须归因，不得删除断言或放宽守卫凑绿。

## 停止条件

出现以下任一情况即停止并如实回报，不反复诊断、不追认超预算：
- 前端单测、构建或契约测试出现失败；
- 发现 013 已验收后端行为或接口被改动；
- 未授权真实素材、外部 CDN 或真实模型/机构外联被引入；
- 总闸或默认开关被擅自开启，或页面状态与真实开关不一致。
