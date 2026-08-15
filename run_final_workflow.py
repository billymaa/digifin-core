"""最终课程作业复现入口。

流程分为两个阶段：
1) 自动完成数据清洗，并准备 MiniLM 浏览器推理输入；
2) 用户用 tools/免费预训练嵌入运行器.html 生成原始向量 JSON 后，
   传入 --embedding-json，继续生成预训练语义结果、财务与 AI 对比、
   知识图谱、主报告与财务专题报告。

不改变任何分析口径；这里只负责编排既有脚本。
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(*args: str) -> None:
    cmd = [sys.executable, *args]
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="AI金融科技课程作业最终版复现入口")
    parser.add_argument("--embedding-json", type=Path, help="浏览器运行器导出的原始 MiniLM 向量 JSON")
    parser.add_argument("--skip-rebuild-base", action="store_true", help="不重跑基础清洗与招聘分析")
    parser.add_argument("--skip-reports", action="store_true", help="只生成数据结果，不生成 PDF 报告")
    args = parser.parse_args()

    if not args.skip_rebuild_base:
        run("src/01_数据清洗与综合分析.py")

    run("src/06_预训练嵌入章节语义分析.py", "--prepare")

    if not args.embedding_json:
        print("\n已生成 MiniLM 输入。下一步：")
        print("1. 用浏览器打开 tools/免费预训练嵌入运行器.html")
        print("2. 选择 work/预训练嵌入输入.json，运行并导出原始向量 JSON")
        print("3. 再执行：python run_final_workflow.py --embedding-json <导出的JSON路径> --skip-rebuild-base")
        return

    if not args.embedding_json.exists():
        raise SystemExit(f"找不到向量文件：{args.embedding_json}")

    run("src/06_预训练嵌入章节语义分析.py", "--postprocess", str(args.embedding_json))
    run("src/07_公司财务与AI布局对比分析.py")
    run("src/02_生成全量交互知识图谱.py")

    if not args.skip_reports:
        run("src/04_生成PDF分析报告.py")
        run("src/08_生成财务与AI布局独立报告.py")

    run("-m", "unittest", "discover", "-s", "tests", "-v")
    print("\n完成：最终课程作业核心数据、语义结果、财务AI对比和报告已复现。")


if __name__ == "__main__":
    main()
