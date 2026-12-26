#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多源证据批次导入 CLI（薄封装 validate_evidence_batch / import_evidence_batch）。

用法：
  python -m app.scripts.import_evidence --file <batch.json> [--check-only]

--check-only 仅做内存校验，绝不调用导入函数或打开数据库；默认模式幂等导入数据库。
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import app.services.evidence as ev  # noqa: E402


def _print_errors(errors):
    for err in errors or []:
        print(
            f"  错误: index={err.get('index')} field={err.get('field')} "
            f"code={err.get('code')} message={err.get('message')}"
        )


def _load_payload(file_path: str):
    """读取并解析 JSON 文件；失败时打印可读错误并返回 None（不抛裸异常）。"""
    path = Path(file_path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except Exception as exc:
        print(f"读取文件失败 invalid_payload: path={file_path} 原因={exc}")
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        print(f"JSON 解析失败 invalid_payload: path={file_path} 行={exc.lineno} 列={exc.colno} {exc.msg}")
        return None


def _run_check_only(payload) -> int:
    result = ev.validate_evidence_batch(payload)
    ok = bool(result.get("ok"))
    print(f"校验结果: ok={ok} count={result.get('count')}")
    _print_errors(result.get("errors"))
    return 0 if ok else 1


def _run_import(payload) -> int:
    # 不传 conn，内部走 app.core.db.connect() 默认连接；校验失败不会打开数据库。
    result = ev.import_evidence_batch(payload)
    ok = bool(result.get("ok"))
    print(
        f"导入结果: ok={ok} count={result.get('count')} "
        f"inserted={result.get('inserted')} "
        f"updated={result.get('updated')} unchanged={result.get('unchanged')}"
    )
    _print_errors(result.get("errors"))
    return 0 if ok else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="导入或离线校验多源证据批次 JSON")
    parser.add_argument("--file", required=True, help="证据批次 JSON 文件路径")
    parser.add_argument(
        "--check-only", action="store_true", help="仅离线校验证据批次，不写入数据库"
    )
    args = parser.parse_args(argv)

    payload = _load_payload(args.file)
    if payload is None:
        return 1
    if args.check_only:
        return _run_check_only(payload)
    return _run_import(payload)


if __name__ == "__main__":
    raise SystemExit(main())
