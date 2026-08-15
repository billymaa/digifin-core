from __future__ import annotations

import csv
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


class OutputRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.summary = json.loads((RESULTS / "analysis_summary.json").read_text(encoding="utf-8"))

    def test_expected_sample_sizes(self) -> None:
        self.assertEqual(self.summary["mda"]["companies"], 30)
        self.assertEqual(self.summary["mda"]["text_files"], 60)
        self.assertEqual(self.summary["total_recruitment_rows"], 17610)
        self.assertEqual(self.summary["recruitment"]["rows"], 7402)

    def test_keyword_requirement(self) -> None:
        self.assertGreaterEqual(self.summary["keyword_count"], 100)
        self.assertEqual(self.summary["keyword_count"], 203)

    def test_company_table_has_30_rows(self) -> None:
        with (RESULTS / "company_semantic_summary.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 30)
        self.assertTrue(all(len(row["股票代码"].zfill(6)) == 6 for row in rows))

    def test_prompt_contract_metrics(self) -> None:
        with (RESULTS / "prompt_metrics.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([row["Prompt版本"] for row in rows], ["v1.0", "v2.0", "v3.0"])
        self.assertEqual(float(rows[-1]["JSON有效率"]), 1.0)
        self.assertEqual(float(rows[-1]["核心字段准确率"]), 1.0)

    def test_risk_scores_are_bounded(self) -> None:
        with (RESULTS / "job_replacement_risk.csv").open(encoding="utf-8-sig", newline="") as f:
            scores = [float(row["AI替代风险分"]) for row in csv.DictReader(f)]
        self.assertTrue(scores)
        self.assertTrue(all(0 <= score <= 100 for score in scores))

    def test_full_interactive_graph(self) -> None:
        summary = json.loads((RESULTS / "knowledge_graph_full_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["companies"], 30)
        self.assertEqual(summary["technologies"], 6)
        self.assertEqual(summary["keywords"], 45)
        self.assertEqual(summary["nodes"], 81)
        self.assertEqual(summary["unique_links"], 135)
        html = (ROOT / "figures" / "knowledge_graph_full_interactive.html").read_text(encoding="utf-8")
        self.assertNotIn("<script src=", html)
        self.assertIn('id="companySelect"', html)
        self.assertIn('id="exportBtn"', html)

    def test_chinese_named_source_files(self) -> None:
        expected = [
            ROOT / "一键生成全部成果.py",
            ROOT / "src" / "01_数据清洗与综合分析.py",
            ROOT / "src" / "02_生成全量交互知识图谱.py",
            ROOT / "src" / "03_生成静态知识图谱.mjs",
            ROOT / "src" / "04_生成PDF分析报告.py",
            ROOT / "src" / "05_生成10分钟PPT演示.mjs",
            ROOT / "src" / "06_预训练嵌入章节语义分析.py",
            ROOT / "src" / "07_公司财务与AI布局对比分析.py",
            ROOT / "src" / "08_生成财务与AI布局独立报告.py",
            ROOT / "tools" / "免费预训练嵌入运行器.html",
            ROOT / "run_final_workflow.py",
            ROOT / "prompts" / "01_基础版提示词.txt",
            ROOT / "prompts" / "02_JSON结构化提示词.txt",
            ROOT / "prompts" / "03_少样本与校验提示词.txt",
        ]
        self.assertTrue(all(path.is_file() and path.stat().st_size > 0 for path in expected))

    def test_finance_ai_outputs(self) -> None:
        summary_path = RESULTS / "公司财务与AI布局分析摘要.json"
        self.assertTrue(summary_path.is_file())
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        self.assertEqual(summary["样本公司数"], 30)
        self.assertAlmostEqual(summary["相关系数"]["资产规模与AI核心词密度_Spearman"], -0.0447163515, places=6)
        self.assertAlmostEqual(summary["相关系数"]["净利率与AI核心词密度_Spearman"], -0.0567296997, places=6)
        self.assertAlmostEqual(summary["财务差异较小公司对_AI相似度中位数"], 0.8757020381, places=6)
        self.assertAlmostEqual(summary["财务差异较大公司对_AI相似度中位数"], 0.8515795231, places=6)

    def test_pretrained_embedding_prepare_stage(self) -> None:
        path = RESULTS / "预训练嵌入_章节文本.csv"
        self.assertTrue(path.is_file())
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 90)
        self.assertEqual(len({row["股票代码"] for row in rows}), 30)
        self.assertTrue(all(row["提取方式"] == "标题命中" for row in rows))


if __name__ == "__main__":
    unittest.main()
