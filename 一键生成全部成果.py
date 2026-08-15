"""一键生成课程作业的分析结果、知识图谱、PDF报告和PPT演示。"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def run(command: list[str], env: dict[str, str] | None = None) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=ROOT, env=env, check=True)


def find_node() -> str | None:
    candidates = [
        shutil.which("node"),
        str(Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe"),
        str(Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def node_env() -> dict[str, str]:
    env = os.environ.copy()
    bundled = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules"
    if bundled.exists():
        env["NODE_PATH"] = str(bundled)
    return env


def main() -> None:
    parser = argparse.ArgumentParser(description="AI金融科技课程作业一键复现")
    parser.add_argument("--skip-graph", action="store_true", help="跳过知识图谱SVG/PNG构建")
    parser.add_argument("--skip-pdf", action="store_true", help="跳过PDF报告构建")
    parser.add_argument("--skip-ppt", action="store_true", help="跳过PPT构建")
    parser.add_argument("--test", action="store_true", help="完成后运行回归测试")
    args = parser.parse_args()

    run([sys.executable, "src/01_数据清洗与综合分析.py"])
    run([sys.executable, "src/02_生成全量交互知识图谱.py"])

    node = find_node()
    if not args.skip_graph:
        if not node:
            raise SystemExit("未找到Node.js。请安装Node 20+，或使用 --skip-graph。")
        run([node, "src/03_生成静态知识图谱.mjs"], node_env())

    if not args.skip_pdf:
        run([sys.executable, "src/04_生成PDF分析报告.py"])

    if not args.skip_ppt:
        if not node:
            raise SystemExit("未找到Node.js。请安装Node 20+，或使用 --skip-ppt。")
        run([node, "src/05_生成10分钟PPT演示.mjs"], node_env())

    if args.test:
        run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])

    print("完成：results/、figures/ 与上级目录中的PDF/PPT已更新。")


if __name__ == "__main__":
    main()
