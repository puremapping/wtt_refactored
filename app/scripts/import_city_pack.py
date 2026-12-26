#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""城市官方数据包导入 CLI（薄封装 city_pack.validate_pack / import_pack）。

用法：
  python -m app.scripts.import_city_pack --pack <dir> [--check-only]

--check-only 仅做离线校验，绝不导入或打开数据库；默认模式调用 import_pack 入库。
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.services.city_pack import validate_pack  # noqa: E402


def _print_errors(errors):
    for err in errors or []:
        print(
            f"  错误: dataset={err.get('dataset')} file={err.get('file')} "
            f"row={err.get('row')} field={err.get('field')} "
            f"code={err.get('code')} message={err.get('message')}"
        )


def _run_check_only(pack_dir: str) -> int:
    report = validate_pack(pack_dir)
    ok = bool(report.get("ok"))
    print(f"校验结果: ok={ok} city={report.get('city')}")
    for ds, info in (report.get("datasets") or {}).items():
        status = info.get("status")
        if status == "present":
            print(
                f"  数据集 {ds}: status={status} rows={info.get('rows')} "
                f"source={info.get('source')} retrieved_at={info.get('retrieved_at')}"
            )
        elif status == "missing":
            print(f"  数据集 {ds}: status={status} reason={info.get('reason')}")
        else:
            print(f"  数据集 {ds}: status={status}")
    _print_errors(report.get("errors"))
    return 0 if ok else 1


def _run_import(pack_dir: str) -> int:
    # 延迟导入：确保 --check-only 路径绝不加载/调用 import_pack。
    from app.services.city_pack import import_pack

    result = import_pack(pack_dir)
    ok = bool(result.get("ok"))
    print(f"导入结果: ok={ok} city={result.get('city')}")
    for ds, bucket in (result.get("counts") or {}).items():
        print(
            f"  数据集 {ds}: inserted={bucket.get('inserted')} "
            f"updated={bucket.get('updated')} unchanged={bucket.get('unchanged')}"
        )
    print(f"  缺失数据集 missing_datasets={result.get('missing_datasets')}")
    _print_errors(result.get("errors"))
    return 0 if ok else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="导入或离线校验城市官方数据包")
    parser.add_argument("--pack", required=True, help="数据包目录路径")
    parser.add_argument(
        "--check-only", action="store_true", help="仅离线校验数据包，不写入数据库"
    )
    args = parser.parse_args(argv)
    if args.check_only:
        return _run_check_only(args.pack)
    return _run_import(args.pack)


if __name__ == "__main__":
    raise SystemExit(main())
