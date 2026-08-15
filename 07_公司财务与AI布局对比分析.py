"""提取公司财务指标，并比较财务差异与AI技术布局差异。

输入：
1. data/processed/mda_2025_annual_texts/*.txt
2. results/company_semantic_summary.csv

输出：
1. results/公司财务与AI布局对比.csv
2. results/公司财务与AI布局分组摘要.csv
3. results/公司财务差异与AI布局配对.csv
4. results/公司财务与AI布局分析摘要.json

口径：金额统一为亿元；盈利能力用归母净利润/营业收入；AI技术布局用六类
技术方向词频构成。资产总额优先读取正文直接披露值；正文缺失时，由年报
“资产及负债状况”中多个资产项目的金额/占总资产比例取中位数反推。
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd


REPO = Path(__file__).resolve().parents[1]
TEXT_DIR = REPO / "data" / "processed" / "mda_2025_annual_texts"
RESULTS = REPO / "results"

MONEY = r"-?\d{1,3}(?:,\d{3})*(?:\.\d+)?"
MONEY_GROUPED_2 = r"-?\d{1,3}(?:,\d{3})+\.\d{2}"
UNITS = {"亿元": 1.0, "万元": 1.0 / 10000, "元": 1.0 / 100000000}

DIRECTION_COLS = [
    "方向_基础模型与算法",
    "方向_大模型与智能交互",
    "方向_数据与知识工程",
    "方向_金融场景与产品",
    "方向_工程平台与信创",
    "方向_安全治理与可信AI",
]

ASSET_ITEMS = [
    "货币资金", "交易性金融资产", "应收账款", "应收票据", "合同资产",
    "存货", "其他流动资产", "应收款项融资", "固定资产", "无形资产",
    "长期股权投资", "其他非流动金融资产", "结算备付金", "融出资金",
]


def amount_to_yi(raw: str, unit: str) -> float:
    """把带千分位的金额换算为亿元。"""
    return float(raw.replace(",", "")) * UNITS[unit]


def earliest_direct_amount(text: str, patterns: list[str]) -> tuple[float | None, str]:
    """从若干正文披露句式中取最早出现的金额。"""
    hits: list[tuple[int, re.Match[str]]] = []
    for pattern in patterns:
        hits.extend((match.start(), match) for match in re.finditer(pattern, text))
    if not hits:
        return None, ""
    _, match = min(hits, key=lambda item: item[0])
    return amount_to_yi(match.group("value"), match.group("unit")), match.group(0)


def quarterly_sum(text: str, labels: list[str]) -> tuple[float | None, str]:
    """从分季度表的前四个季度金额相加得到年度值，金额单位为元。"""
    number_re = re.compile(MONEY_GROUPED_2)
    candidates: list[tuple[int, float, str]] = []
    for label in labels:
        for match in re.finditer(label, text):
            window = text[match.end(): match.end() + 600]
            values = [float(x.replace(",", "")) for x in number_re.findall(window)]
            if len(values) >= 8:
                annual_yi = sum(values[:4]) / 100000000
                candidates.append((match.start(), annual_yi, label))
    if not candidates:
        return None, ""
    _, value, label = min(candidates, key=lambda item: item[0])
    return value, f"分季度表：{label}前四季度合计"


def extract_revenue(text: str) -> tuple[float | None, str]:
    patterns = [
        rf"报告期内[，,]?公司(?:全年)?实现营业(?:总)?收入(?:为|约)?(?P<value>{MONEY})(?P<unit>亿元|万元|元)",
        rf"(?:2025年|2025年度)[，,]?公司(?:全年)?实现营业(?:总)?收入(?:为|约)?(?P<value>{MONEY})(?P<unit>亿元|万元|元)",
        rf"公司(?:2025年度)?实现营业(?:总)?收入(?:为|约)?(?P<value>{MONEY})(?P<unit>亿元|万元|元)",
        rf"全年实现营业总收入(?:为|约)?(?P<value>{MONEY})(?P<unit>亿元|万元|元)",
    ]
    value, evidence = earliest_direct_amount(text, patterns)
    if value is not None:
        return value, "正文直接披露：" + evidence

    # 深交所年报的“营业收入构成”表通常给出精确的年度合计值，单位为元。
    table_match = re.search(
        rf"营业收入合计(?P<value>{MONEY_GROUPED_2})100(?:\.00)?%", text
    )
    if table_match:
        value = float(table_match.group("value").replace(",", "")) / 100000000
        return value, "营业收入构成表：营业收入合计"
    return quarterly_sum(text, ["营业收入", "营业总收入"])


def extract_profit(text: str) -> tuple[float | None, str]:
    profit_labels = (
        "归属于上市公司股东的净利润|归属于上市公司股东净利润|"
        "归属上市公司股东的净利润|归属于股东的净利润|归属上市公司股东净利润|"
        "归属于母公司所有者的净利润|(?<!扣非)归母净利润"
    )
    patterns = [
        rf"(?:实现)?(?:{profit_labels})(?:为|约)?(?P<value>{MONEY})(?P<unit>亿元|万元|元)",
    ]
    value, evidence = earliest_direct_amount(text, patterns)
    if value is not None:
        return value, "正文直接披露：" + evidence

    loss_labels = (
        "归属于上市公司股东的净亏损|归属于上市公司股东净亏损|"
        "归属上市公司股东的净亏损|归母净亏损"
    )
    loss_patterns = [
        rf"(?:实现)?(?:{loss_labels})(?:为|约)?(?P<value>{MONEY})(?P<unit>亿元|万元|元)",
    ]
    value, evidence = earliest_direct_amount(text, loss_patterns)
    if value is not None:
        return -abs(value), "正文直接披露：" + evidence

    quarterly_value, quarterly_evidence = quarterly_sum(text, [
        "归属于上市公司股东的净利润",
        "归属于上市公司股东净利润",
        "归属于股东的净利润",
    ])
    if quarterly_value is not None:
        return quarterly_value, quarterly_evidence

    # 少数MD&A只披露扣非归母净利润，保留代理口径标记，避免伪造缺失值。
    proxy_patterns = [
        rf"扣非归母净利润(?:为|约)?(?P<value>{MONEY})(?P<unit>亿元|万元|元)",
        rf"归属于上市公司股东的扣除非经常性损益(?:后)?的净利润(?:为|约)?(?P<value>{MONEY})(?P<unit>亿元|万元|元)",
    ]
    value, evidence = earliest_direct_amount(text, proxy_patterns)
    if value is not None:
        return value, "代理口径（扣非归母净利润）：" + evidence
    return None, ""


def infer_assets_from_table(text: str) -> tuple[float | None, str]:
    """由资产项目金额/占比反推总资产，使用多个有效项目估计值的中位数。"""
    starts = [pos for marker in ("资产构成重大变动情况", "资产及负债状况")
              if (pos := text.find(marker)) >= 0]
    if not starts:
        return None, ""
    sub = text[min(starts): min(starts) + 12000]
    item_alt = "|".join(map(re.escape, ASSET_ITEMS))
    pattern = re.compile(
        rf"(?P<item>{item_alt})(?P<amount>{MONEY_GROUPED_2})(?P<pct>\d{{1,3}}(?:\.\d{{1,4}})?)%?"
    )
    estimates: list[tuple[str, float, float, float]] = []
    seen_items: set[str] = set()
    for match in pattern.finditer(sub):
        item = match.group("item")
        if item in seen_items:
            continue
        seen_items.add(item)
        amount = float(match.group("amount").replace(",", ""))
        pct = float(match.group("pct"))
        if not 0.5 <= pct <= 100:
            continue
        total = amount / (pct / 100) / 100000000
        if total > 0 and math.isfinite(total):
            estimates.append((item, amount, pct, total))
    if not estimates:
        return None, ""
    totals = np.array([x[3] for x in estimates], dtype=float)
    median = float(np.median(totals))
    # 剔除因表格拼接或占比舍入造成的明显异常，再取一次中位数。
    relative = np.abs(totals - median) / max(abs(median), 1e-9)
    kept = totals[relative <= 0.08]
    if len(kept):
        median = float(np.median(kept))
    items = "、".join(x[0] for x in estimates[:4])
    return median, f"资产项目金额/占比反推（{items}等，共{len(estimates)}项）"


def extract_assets(text: str) -> tuple[float | None, str]:
    patterns = [
        rf"(?:报告期末|报告期期末)[，,]?(?:公司)?(?:资产总额|总资产)(?:为|达到)?(?P<value>{MONEY})(?P<unit>亿元|万元|元)",
        rf"2025年末[，,]?(?:公司)?(?:资产总额|总资产)(?:为|达到)?(?P<value>{MONEY})(?P<unit>亿元|万元|元)",
    ]
    value, evidence = earliest_direct_amount(text, patterns)
    if value is not None:
        return value, "正文直接披露：" + evidence
    return infer_assets_from_table(text)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom else 0.0


def mode_text(values: pd.Series) -> str:
    counts = Counter(str(x) for x in values if pd.notna(x))
    return counts.most_common(1)[0][0] if counts else ""


def safe_float(value: float | np.floating) -> float:
    return float(value) if pd.notna(value) else float("nan")


def spearman(a: pd.Series, b: pd.Series) -> float:
    """用秩的Pearson相关计算Spearman系数，避免额外依赖SciPy。"""
    return safe_float(a.rank(method="average").corr(b.rank(method="average")))


def main() -> None:
    company = pd.read_csv(RESULTS / "company_semantic_summary.csv", dtype={"股票代码": str})
    company["股票代码"] = company["股票代码"].str.zfill(6)

    records = []
    for _, row in company.iterrows():
        code = row["股票代码"]
        files = sorted(TEXT_DIR.glob(f"{code}_*.txt"))
        if len(files) != 1:
            raise RuntimeError(f"{code} 年报文本数量异常：{len(files)}")
        text = files[0].read_text(encoding="utf-8", errors="replace").replace(" ", "")
        assets, assets_source = extract_assets(text)
        revenue, revenue_source = extract_revenue(text)
        profit, profit_source = extract_profit(text)
        records.append({
            "股票代码": code,
            "股票简称": row["股票简称"],
            "总资产_亿元": assets,
            "营业收入_亿元": revenue,
            "归母净利润_亿元": profit,
            "总资产来源": assets_source,
            "营业收入来源": revenue_source,
            "归母净利润来源": profit_source,
        })

    finance = pd.DataFrame(records)
    missing = finance[["总资产_亿元", "营业收入_亿元", "归母净利润_亿元"]].isna().sum()
    if int(missing.sum()) != 0:
        bad = finance[finance[["总资产_亿元", "营业收入_亿元", "归母净利润_亿元"]].isna().any(axis=1)]
        raise RuntimeError("财务指标仍有缺失：" + bad.to_dict("records").__repr__())

    merged = company.merge(finance, on=["股票代码", "股票简称"], how="inner", validate="one_to_one")
    merged["净利率"] = merged["归母净利润_亿元"] / merged["营业收入_亿元"]
    merged["资产规模组"] = pd.qcut(
        np.log1p(merged["总资产_亿元"]), 3, labels=["小型", "中型", "大型"]
    ).astype(str)

    positive_median = float(merged.loc[merged["净利率"] > 0, "净利率"].median())
    merged["盈利组"] = np.where(
        merged["净利率"] <= 0,
        "亏损",
        np.where(merged["净利率"] <= positive_median, "低盈利", "高盈利"),
    )

    direction_matrix = merged[DIRECTION_COLS].astype(float).to_numpy()
    direction_totals = np.maximum(direction_matrix.sum(axis=1, keepdims=True), 1.0)
    direction_shares = direction_matrix / direction_totals
    merged["AI布局集中度_HHI"] = np.square(direction_shares).sum(axis=1)
    merged["AI布局广度_1减HHI"] = 1 - merged["AI布局集中度_HHI"]

    log_assets = np.log1p(merged["总资产_亿元"].astype(float))
    asset_z = (log_assets - log_assets.mean()) / log_assets.std(ddof=0)
    margin_z = (merged["净利率"] - merged["净利率"].mean()) / merged["净利率"].std(ddof=0)
    merged["资产规模Z分数"] = asset_z
    merged["盈利能力Z分数"] = margin_z
    merged["综合财务差异度"] = np.sqrt(asset_z ** 2 + margin_z ** 2)

    # 成对比较：财务距离越大，表示资产规模和盈利能力差异越大；AI相似度越高，
    # 表示六类技术方向构成越接近。
    pair_rows = []
    for i, j in combinations(range(len(merged)), 2):
        financial_distance = math.sqrt(
            (float(asset_z.iloc[i]) - float(asset_z.iloc[j])) ** 2
            + (float(margin_z.iloc[i]) - float(margin_z.iloc[j])) ** 2
        )
        ai_similarity = cosine_similarity(direction_shares[i], direction_shares[j])
        pair_rows.append({
            "公司A": merged.iloc[i]["股票简称"],
            "公司B": merged.iloc[j]["股票简称"],
            "财务差异度": financial_distance,
            "AI技术布局相似度": ai_similarity,
            "AI技术布局差异度": 1 - ai_similarity,
            "公司A资产组": merged.iloc[i]["资产规模组"],
            "公司B资产组": merged.iloc[j]["资产规模组"],
            "公司A盈利组": merged.iloc[i]["盈利组"],
            "公司B盈利组": merged.iloc[j]["盈利组"],
        })
    pairs = pd.DataFrame(pair_rows)
    low_q = float(pairs["财务差异度"].quantile(0.25))
    high_q = float(pairs["财务差异度"].quantile(0.75))
    low_pairs = pairs[pairs["财务差异度"] <= low_q]
    high_pairs = pairs[pairs["财务差异度"] >= high_q]

    group_rows = []
    for group_type, group_col, order in [
        ("资产规模", "资产规模组", ["小型", "中型", "大型"]),
        ("盈利能力", "盈利组", ["亏损", "低盈利", "高盈利"]),
    ]:
        for group_name in order:
            block = merged[merged[group_col] == group_name]
            group_rows.append({
                "分组维度": group_type,
                "组别": group_name,
                "公司数": int(len(block)),
                "总资产中位数_亿元": float(block["总资产_亿元"].median()),
                "净利率中位数": float(block["净利率"].median()),
                "AI核心词密度中位数_每万字": float(block["AI核心词密度_每万字"].median()),
                "AI招聘占比中位数": float(block["AI招聘占比"].median()),
                "AI布局广度均值": float(block["AI布局广度_1减HHI"].mean()),
                "主要技术方向众数": mode_text(block["主技术方向"]),
            })
    group_summary = pd.DataFrame(group_rows)

    correlations = {
        "资产规模与AI核心词密度_Spearman": spearman(log_assets, merged["AI核心词密度_每万字"]),
        "资产规模与AI布局广度_Spearman": spearman(log_assets, merged["AI布局广度_1减HHI"]),
        "资产规模与AI招聘占比_Spearman": spearman(log_assets, merged["AI招聘占比"]),
        "净利率与AI核心词密度_Spearman": spearman(merged["净利率"], merged["AI核心词密度_每万字"]),
        "净利率与AI布局广度_Spearman": spearman(merged["净利率"], merged["AI布局广度_1减HHI"]),
        "净利率与AI招聘占比_Spearman": spearman(merged["净利率"], merged["AI招聘占比"]),
    }

    same_despite_finance = high_pairs.sort_values(
        ["AI技术布局相似度", "财务差异度"], ascending=[False, False]
    ).head(5)
    different_despite_finance = low_pairs.sort_values(
        ["AI技术布局相似度", "财务差异度"], ascending=[True, True]
    ).head(5)

    direct_asset_count = int(finance["总资产来源"].str.startswith("正文直接披露").sum())
    summary = {
        "样本公司数": int(len(merged)),
        "金额单位": "亿元",
        "资产直接披露公司数": direct_asset_count,
        "资产反推公司数": int(len(merged) - direct_asset_count),
        "正盈利公司数": int((merged["归母净利润_亿元"] > 0).sum()),
        "亏损公司数": int((merged["归母净利润_亿元"] <= 0).sum()),
        "总资产最小值_亿元": float(merged["总资产_亿元"].min()),
        "总资产最大值_亿元": float(merged["总资产_亿元"].max()),
        "净利率最小值": float(merged["净利率"].min()),
        "净利率最大值": float(merged["净利率"].max()),
        "相关系数": correlations,
        "财务差异较小公司对_AI相似度中位数": float(low_pairs["AI技术布局相似度"].median()),
        "财务差异较大公司对_AI相似度中位数": float(high_pairs["AI技术布局相似度"].median()),
        "高财务差异但AI布局相似_TOP5": same_despite_finance[[
            "公司A", "公司B", "财务差异度", "AI技术布局相似度"
        ]].to_dict("records"),
        "低财务差异但AI布局不同_TOP5": different_despite_finance[[
            "公司A", "公司B", "财务差异度", "AI技术布局相似度"
        ]].to_dict("records"),
        "口径限制": [
            "资产反推值受年报占比四舍五入影响，适合分组比较，不替代审计财务报表。",
            "相关系数和公司对比较仅描述30家公司样本，不作因果推断。",
            "AI布局来自MD&A六类关键词构成，反映披露侧技术重心，不等同于AI收入。",
        ],
    }

    keep_cols = [
        "股票代码", "股票简称", "总资产_亿元", "营业收入_亿元", "归母净利润_亿元", "净利率",
        "资产规模组", "盈利组", "资产规模Z分数", "盈利能力Z分数", "综合财务差异度",
        "AI核心词密度_每万字", "AI招聘占比", "主技术方向", "AI布局集中度_HHI",
        "AI布局广度_1减HHI", *DIRECTION_COLS,
        "总资产来源", "营业收入来源", "归母净利润来源",
    ]
    RESULTS.mkdir(parents=True, exist_ok=True)
    merged[keep_cols].sort_values("股票代码").to_csv(
        RESULTS / "公司财务与AI布局对比.csv", index=False, encoding="utf-8-sig"
    )
    group_summary.to_csv(
        RESULTS / "公司财务与AI布局分组摘要.csv", index=False, encoding="utf-8-sig"
    )
    pairs.sort_values("财务差异度", ascending=False).to_csv(
        RESULTS / "公司财务差异与AI布局配对.csv", index=False, encoding="utf-8-sig"
    )
    (RESULTS / "公司财务与AI布局分析摘要.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
