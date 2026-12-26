"""US2-E：脚本证据基准入口；只运行离线假模型，不接入发布门禁。

录制/回放选项仅缓存离线假模型响应；即使允许 live，本入口也不会创建
真实客户端。结果只能作为 scripted_logic 证据，不能代表真实模型质量。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from app.services.conversation.simulation.harness import STRATEGY_VERSIONS, run_simulation
from app.services.conversation.simulation.metrics import build_metric_report, render_markdown
from app.services.conversation.simulation.personas import load_default_benchmark
from app.services.conversation.simulation.replay import ReplayableLLM, request_hash
from app.services.conversation.simulation.simulators import ScriptedPersonaSimulator


class OfflineTargetLLM:
    """只从用户可见话术做少量确定性抽取；不读取 persona 或真值。

    刻意保持简化，无法抽取的内容留空；指标照实报告，不伪造理想画像。
    两种策略使用相同实现，策略效果由真实 conversation.chat 的逻辑决定。
    """

    def json_chat(self, messages, **kwargs):
        # 抽取 prompt 的末条消息含编号用户发言；只读最后一条用户原话。
        lines = re.findall(r"^\d+\. (.*)$", messages[-1]["content"], re.MULTILINE)
        text = lines[-1] if lines else ""
        profile = {}
        motives = (
            ("恢复/逃离", ("累", "放空", "躲一躲", "清静")),
            ("连接/关系", ("陪", "爸妈", "家里人")),
            ("表达/展示", ("拍照", "照片", "出片")),
            ("探索/新奇", ("新鲜", "没见过", "没去过")),
            ("文化/沉浸", ("历史", "文化", "深度")),
            ("美食/感官", ("吃", "老字号")),
            ("成就/完成", ("打卡", "完成")),
        )
        for value, words in motives:
            if any(word in text for word in words):
                profile["primary"] = value
                break
        # 不从 prompt 里的示例/城市覆盖说明抽取，不将模型上下文当用户事实。
        cities = re.findall(r"北京|成都|西安|南京|武汉|杭州|广州|重庆|长沙|苏州|上海", text)
        if cities:
            profile["destination"] = cities[-1]
        hours = re.search(r"([0-9]+|十二|十|八|六|四)(?:个)?小时", text)
        if hours:
            raw = hours.group(1)
            profile["hours"] = int(raw) if raw.isdigit() else {"十二": 12, "十": 10, "八": 8, "六": 6, "四": 4}[raw]
        elif "一天" in text or "一整天" in text:
            profile["hours"] = 8
        for value, words in (("情侣", ("对象", "女朋友", "男朋友")),
                             ("父母", ("爸妈", "父母")),
                             ("朋友", ("朋友",)),
                             ("独自", ("一个人", "独自", "自己"))):
            if any(word in text for word in words):
                profile["companions"] = value
                break
        # 缓存以 sort_keys 写 JSON，保持首次运行与回放的字段顺序一致。
        return dict(sorted(profile.items()))

    def chat_raw(self, messages, **kwargs):
        # 故意给相同的朴素回复，验证编排层纠偏；不是模拟真实模型优劣。
        return SimpleNamespace(content="你想去哪个城市？", tool_calls=None)


class CheckedReplayLLM(ReplayableLLM):
    """编排层会吞模型异常；额外留失败标记，防止缓存缺失被报成成功。"""

    failed = False

    def json_chat(self, *args, **kwargs):
        try:
            return super().json_chat(*args, **kwargs)
        except Exception:
            self.failed = True
            raise

    def chat_raw(self, *args, **kwargs):
        try:
            return super().chat_raw(*args, **kwargs)
        except Exception:
            self.failed = True
            raise


def _strategies(value):
    modes = value.split(",")
    if (not modes or any(mode not in STRATEGY_VERSIONS for mode in modes)
            or len(set(modes)) != len(modes)):
        raise argparse.ArgumentTypeError("strategies 只接受不重复的 baseline/guided（逗号分隔）")
    return modes


def _parser():
    parser = argparse.ArgumentParser(description="运行离线脚本对话基准（零真实模型调用）")
    parser.add_argument("--benchmark", default="g1-personas", choices=["g1-personas"])
    parser.add_argument("--strategies", type=_strategies, default="baseline,guided")
    parser.add_argument("--output-dir", type=Path, help="报告目录；默认新建系统临时目录")
    parser.add_argument("--replay-dir", type=Path, help="离线目标响应缓存目录")
    parser.add_argument("--record", action="store_true", help="录制离线假模型响应，须同时允许 live")
    parser.add_argument("--allow-live", action="store_true", help="录制显式授权；本入口仍不调用真实模型")
    return parser


def main(argv=None):
    """返回退出码，参数错误不向调用者抛 SystemExit；不打印异常原文。"""
    parser = _parser()
    try:
        args = parser.parse_args(argv)
        if args.record and not (args.allow_live and args.replay_dir):
            parser.error("--record 必须同时指定 --allow-live 和 --replay-dir")
        if args.allow_live and not args.record:
            parser.error("--allow-live 必须与 --record 一起使用；此入口仅提供离线模型")
    except SystemExit as exc:
        return int(exc.code)

    started = time.perf_counter()
    try:
        personas = load_default_benchmark()
        traces = {mode: [] for mode in args.strategies}
        for persona in personas:
            for mode in args.strategies:
                target = OfflineTargetLLM()
                if args.replay_dir is not None:
                    target = CheckedReplayLLM(
                        inner=target if args.record else None,
                        mode="record" if args.record else "replay",
                        replay_dir=args.replay_dir / persona.persona_id / mode,
                        metadata={
                            "component": "target_llm", "persona_id": persona.persona_id,
                            "persona_hash": request_hash(persona.model_dump(mode="json")),
                            "strategy_mode": mode, "strategy_version": STRATEGY_VERSIONS[mode],
                            "model_id": "fake", "params": {},
                        },
                    )
                trace = run_simulation(
                    persona, strategy_mode=mode, target_llm=target,
                    simulator=ScriptedPersonaSimulator(persona), benchmark_id=args.benchmark,
                )
                if getattr(target, "failed", False):
                    print("评估失败：离线录制/回放失败，请检查缓存与运行指纹。", file=sys.stderr)
                    return 1
                traces[mode].append(trace)
        # build_metric_report 内部对 traces canonical JSON 求 SHA-256。
        report = build_metric_report(
            traces, benchmark_id=args.benchmark, evidence_level="scripted_logic",
            supported_cities=["北京", "成都"],
            warnings=["离线假目标仅作简化抽取与固定回复；本报告不代表真实模型质量。"],
        )
        output = args.output_dir if args.output_dir is not None else Path(tempfile.mkdtemp(prefix="guidance-eval-"))
        output.mkdir(parents=True, exist_ok=True)
        json_text = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        # 使用落盘 JSON 同一份数据渲染；不维护另一套 Markdown 数字。
        (output / "report.json").write_text(json_text, encoding="utf-8")
        (output / "report.md").write_text(render_markdown(json.loads(json_text)), encoding="utf-8")
        elapsed = time.perf_counter() - started
        print(f"报告目录: {output.resolve()}")
        print(f"personas={report['personas']['total']}; by_style={json.dumps(report['personas']['by_style'], sort_keys=True)}; "
              f"scenarios={sum(len(items) for items in traces.values())}; elapsed_seconds={elapsed:.3f}")
        return 1 if any(t["terminal_reason"] == "conversation_error" for items in traces.values() for t in items) else 0
    except Exception:
        # 第三方异常可能夹带凭证或原始响应，日志只输出固定错误。
        print("评估失败：请检查基准、缓存或输出目录；未输出底层异常以保护敏感信息。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
