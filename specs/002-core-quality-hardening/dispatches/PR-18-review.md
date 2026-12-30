# PR #18 外部线审查任务书（Issue #10 · /api/recommend 归一化口径统一）

- **PR**：https://github.com/puremapping/wtt_refactored/pull/18 （`feat/issue-10` → `main`，作者 `weige881`）
- **任务书副本**：`specs/002-core-quality-hardening/dispatches/EXT-10.md`
- **CI**：`verify` pending（run 51934513765）
- **文件**：`app/routers/itinerary.py`（+9/−3）、`app/services/recommend.py`（+10/−3）、`tests/test_recommend_hardening.py`（+47/−0）。未改 `tests/test_recommend_p2.py`（白名单内可选），全在白名单内。PR 自报全量 2000 passed / 0 failed。
- **本地参考**：`app/services/recommend.py`（含 `_normalize_intensity:218`、`_normalize_top_k:256` 基线实现）、`app/routers/itinerary.py:20-40`。

## Issue #10 验收判据
1. `intensity` 与 `top_k` 的默认值、类型校验、上下界截断在路由层与 service 层完全一致，单一函数提供归一化且被两处复用。
2. 参数矩阵覆盖 `None`、缺失、`0`、负数、超上界、字符串数字、小数、布尔值、非字符串对象，非法输入按既有契约返回 400 或归一化，行为有明确测试锁定。
3. `/api/recommend` 成功响应键集合与既有契约、OpenAPI baseline 完全不变。
4. 全部测试离线，零真实网络、模型、密钥，`data/wtt.db` 测试前后不存在或字节不变。

## diff 要点
- 路由 `recommend`：`await request.json()` 包 try/except `(ValueError, UnicodeError)`，非 dict 返回 400 `{"detail": "请求体必须是 JSON 对象"}`；`intensity, top_k = rec_svc.normalize_recommend_params(**{key: body[key] for key in ("intensity", "top_k") if key in body})`；其余 `mot`、`city` 照旧调用 `rec_svc.recommend(...)`。
- 服务：`DEFAULT_TOP_K = 8`（新增常量）；新增 `normalize_recommend_params(intensity=DEFAULT_INTENSITY, top_k=DEFAULT_TOP_K) -> tuple[int, int | None]` 调 `_normalize_intensity` 与 `_normalize_top_k`；`recommend(motivation, intensity=DEFAULT_INTENSITY, top_k=DEFAULT_TOP_K, city=None)`（原默认 `top_k=10` 改为 `DEFAULT_TOP_K=8`）内部改调 `normalize_recommend_params`。
- 测试：参数化 14 组 `params, expected`（含 `{}`、`intensity=None`、`0`、负数、`10**9`、`" 4 "`、`"4.9"`/`"2.0"`、`2.9`/`2.5`、布尔、dict/list、`"nan"`/`"inf"`），断言 `normalize_recommend_params`、直接 `rec.recommend` 与 `TestClient(app).post("/api/recommend", ...)` 三者一致；非对象 body（`null`/`[]`/`bad`）返回 400。

## 重点审查问题
1. **`recommend` 函数默认参数 `top_k` 从 `10` 改为 `8` 的连带影响**：搜索本地代码（`app/`、`products/`、`tests/`）调用 `recommend(` 或 `rec_svc.recommend` 时不传 `top_k` 的位置，判断是否改变既有行为、是否应明确写进 Issue/PR（Issue #10 判据 1 要求两层默认值一致，默认统一为 API 的 8 是合理方向，但需确认没有破坏依赖默认 10 的既有测试/小程序接口）。
2. **`_normalize_top_k` 边界**：读完函数剩余几行（`app/services/recommend.py:271` 之后），确认 `10**9` 是否被截断到上限（测试 expected 写 `10**9` 且断言 `len(direct) == min(...,12)`，若 `_normalize_top_k` 实际把超大值截到 50 或返回 None，测试是否会对不上——尤其 PR 正文写「超大正整数最多返回全部候选」，核对代码是否一致）。
3. **非 JSON body 状态码**：原路由对非法 JSON 会抛未处理异常（500 或 422?），现改为 400，符合 Issue 判据 2「非法输入按既有契约返回 400 或归一化」，检查 `OpenAPI baseline` 未变（404/422 描述未改）。
4. **测试写域**：新测试用 `TestClient(app)` 未显式指定临时 DB 或清 cookie 之外状态，检查是否与 `tests/conftest.py` 的 `tmp_db` fixture 自动隔离兼容（`test_recommend_hardening.py` 顶部其它测试用 `tmp_path`，新用例直接 `TestClient(app)` 不带 fixture——是否会创建 `data/wtt.db` 或受其它测试污染？CI pending，作者自报 `data/wtt.db` 不存在）。

## 回报格式
结论（通过 / 打回 + 逐条判据）→ 证据路径（文件:行号）→ 下一步建议（是否可 approve/merge，或需等 CI 转绿后合并）。
