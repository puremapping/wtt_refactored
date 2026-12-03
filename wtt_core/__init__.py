#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wtt_core —— 父项目与子项目共享的无依赖纯逻辑。

边界（见 CONTRIBUTING.md §二）：
  - 只放纯计算：不碰 DB、不碰 config、不碰网络、不 import app.*
  - 父项目通过 app/services/* re-export 保持原有 import 路径不变
  - 子项目直接 import wtt_core，不再 import app.* 的私有符号

新增符号的准入判据：被 2 个以上项目真实使用 + 无 app.* 依赖 + 纯计算。
"""
