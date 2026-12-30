# T-U2E · US2 独立回归收口（加开并行）

依据：已批 tasks.md T022；T-U2A/B/C/D 与 C0/C1 均已完成，写域互斥。
目标：仅做 US2 定向回归收口（只读业务代码），输出六场景逐项结论与证据。
写域：仅可选新增 `specs/013-two-repo-integration/us2-checkpoint.md`；禁止改业务/测试/baseline。
验收：`tests/test_013_city_data_and_weather.py` 与路线/城市包定向通过、逐项对应 spec US2 六场景、主库不存在；全量90项失败不掩盖、不宣称工作区全绿。进程启动前.env屏蔽/禁网/FakeLLM/临时库。≤10分钟，完整命令/输出/exit/主库留Temp。回报结论→证据→下一步。