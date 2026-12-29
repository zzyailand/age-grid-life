# -*- coding: utf-8 -*-
"""命令行入口：python -m configdb [配置目录] [--report-dir 目录]

默认加载项目根下的 config/core_loop，并在项目根写出：
    核心循环配置加载报告-CORE-C1.json
    核心循环配置加载报告-CORE-C1.md
存在 ERROR 时退出码为 1，否则为 0。
"""

import argparse
import os
import sys

from .database import ConfigDatabase
from .validator import Validator

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(PACKAGE_DIR)
DEFAULT_CONFIG_DIR = os.path.join(PROJECT_ROOT, "config", "core_loop")
REPORT_BASENAME = "核心循环配置加载报告-CORE-C1"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="加载并校验年龄走格核心循环配置（CORE-C1）")
    parser.add_argument("config_dir", nargs="?", default=DEFAULT_CONFIG_DIR,
                        help="配置目录，默认 config/core_loop")
    parser.add_argument("--report-dir", default=PROJECT_ROOT,
                        help="报告输出目录，默认项目根")
    args = parser.parse_args(argv)

    if not os.path.isdir(args.config_dir):
        print("配置目录不存在：%s" % args.config_dir, file=sys.stderr)
        return 2

    db = ConfigDatabase(args.config_dir).load()
    report = Validator(db).validate()

    os.makedirs(args.report_dir, exist_ok=True)
    json_path = os.path.join(args.report_dir, REPORT_BASENAME + ".json")
    md_path = os.path.join(args.report_dir, REPORT_BASENAME + ".md")
    with open(json_path, "w", encoding="utf-8") as f:
        f.write(report.to_json())
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(report.to_markdown())

    # 控制台摘要
    print("=" * 64)
    print("配置目录：%s" % args.config_dir)
    print("表数量：%d" % len(db.tables))
    for name, table in db.tables.items():
        print("  - %-15s %-22s %3d 行" % (name, table.file, len(table.rows)))
    print("-" * 64)
    print("ERROR %d / WARNING %d / INFO %d" % (
        len(report.errors), len(report.warnings), len(report.infos)))
    for issue in report.issues:
        loc = []
        if issue.table:
            loc.append(issue.table)
        if issue.row is not None:
            loc.append("行%s" % issue.row)
        if issue.column:
            loc.append(issue.column)
        print("[%s] %s %s — %s" % (
            issue.severity, issue.code,
            "/".join(loc), issue.message))
    print("-" * 64)
    print("JSON 报告：%s" % json_path)
    print("Markdown 报告：%s" % md_path)
    print("=" * 64)

    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
