# 协作结构设计（wtt_core 共享包）

**状态：✅ 已落地**　**日期：2026-11-12**

> 落地验收（4 条全过）：wtt_core 零 app.* 依赖；父+子 305 项测试全绿；
> 子项目不再 import app.* 私有符号；wtt_core 脱离 app 独立 import 通过；
> uv.lock 已生成入库。

## 要解决的问题

子项目在直接 import 父项目的源码，甚至 import 私有符号：

```
products/miniapp/mvp/platform/server.py
    from app.services.conversation.profile import _PLACEHOLDER_VALUES   ← 私有
    from app.services.auth import hash_password, verify_password
experiments/ux-refactor/jaccard_diag.py
    from app.services.recommend import recommend                        ← 重依赖
```

后果：父项目改实现 → 子项目静默坏；两人同时改 `app/` → 必冲突。这是协作的真瓶颈。

## 设计原则

**只抽真正无依赖的共享纯逻辑，不搬整个 `app/`。**

判据：一个符号要进 `wtt_core`，必须——
1. 纯计算，不碰 DB、不碰 config、不碰网络
2. 被两个以上的项目（父/子）真实使用
3. 不依赖 `app.*` 里的其他模块

不满足的留在原处，子项目按需 import 公开 API（但不 import 私有符号）。

## 包边界

```
wtt_core/                          ← 新：无依赖共享包
├── __init__.py
├── profile.py                     ← 动机七类、画像字段、占位词清洗、public_profile
└── auth.py                        ← hash_password / verify_password（纯函数）
```

| 符号 | 来源 | 理由 |
|---|---|---|
| `MOTIVATIONS` / `PROFILE_FIELDS` / `LIST_FIELDS` | profile | 子项目当常量用 |
| `PLACEHOLDER_VALUES` / `is_placeholder()` | profile | 私有 → 提升为公开 API |
| `public_profile()` / `profile_summary()` | profile | 子项目已 import |
| `hash_password` / `verify_password` | auth | 纯函数（仅依赖 hashlib），子项目已 import |

**不进 core**：
- `recommend` —— 依赖 DB + city 数据，重；诊断脚本专用，保持 `from app.services...`
- `profile` 里的 `Conversation` 类型引用 —— 只做 TYPE_CHECKING，不强依赖
- 所有 router / 业务服务 —— 只有父项目用

## 落地后各项目依赖方向

```
app/services/profile.py ─┐
app/services/auth.py    ─┼──► wtt_core（re-export，父项目公开 API）
products/miniapp/            ─┘    └── 直接 import wtt_core，不再 import app.*
experiments/ux-refactor/              └── 诊断脚本仍 import app.services.recommend（合理，重依赖）
```

**re-export 的关键**：父项目自己的代码继续 `from app.services.profile import ...`，
由 `app/services/profile.py` 从 `wtt_core` 导入并转发。这样父项目零改动，子项目走干净接口。

## 验收判据

```
1. wtt_core 内零 app.* import（grep 验证）
2. 父项目 pytest 275 全绿（re-export 不破坏原行为）
3. 子项目 import wtt_core 跑通，不再碰 app.services 私有符号
4. uv.lock 入库，两条线装同一套依赖
```

## 工作树结论

抽包前不建议 `git worktree` —— 子项目 import 父 `app/`，worktree 里的 `app` 是独立快照，
两边改了不互通，反而更乱。抽包后子项目只依赖 `wtt_core`，才适合独立 worktree。

当前继续用「分支 + 明确路径提交 + [线] 前缀」的既有规矩。
