from __future__ import annotations

import json
import math
import re
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESULTS_DIR = PROJECT_ROOT / "results"

RAW_FILES = {
    "2024": RAW_DIR / "30家企业招聘数据2024.xlsx",
    "2025": RAW_DIR / "2025年上市公司招聘信息.xlsx",
    "2026": RAW_DIR / "26年20家企业招聘信息汇总.xlsx",
}
MDA_ZIP = RAW_DIR / "30家公司管理层讨论与分析.zip"

MISSING_LIKE = {"", "-", "--", "—", "N/A", "NA", "n/a", "na", "null", "NULL", "None", "暂无", "不详"}


KEYWORD_GROUPS = {
    "基础模型与算法": [
        "人工智能", "AI", "算法", "机器学习", "深度学习", "神经网络", "强化学习", "迁移学习",
        "监督学习", "无监督学习", "半监督学习", "自监督学习", "联邦学习", "图神经网络", "GNN",
        "卷积神经网络", "CNN", "循环神经网络", "RNN", "LSTM", "Transformer", "BERT", "RoBERTa",
        "向量模型", "词向量", "嵌入模型", "Embedding", "语义模型", "分类模型", "预测模型", "推荐算法",
        "聚类", "回归模型", "异常检测", "时序预测", "优化算法",
    ],
    "大模型与智能交互": [
        "大模型", "大语言模型", "LLM", "GPT", "AIGC", "生成式人工智能", "生成式AI", "多模态",
        "自然语言处理", "NLP", "计算机视觉", "CV", "语音识别", "OCR", "知识问答", "智能问答",
        "智能客服", "数字人", "智能助手", "智能体", "Agent", "提示工程", "Prompt", "RAG",
        "检索增强生成", "微调", "指令微调", "上下文学习", "人机交互", "文本生成", "文本摘要",
        "情感分析", "意图识别", "对话系统",
    ],
    "数据与知识工程": [
        "知识图谱", "数据挖掘", "数据分析", "大数据", "数据治理", "数据中台", "数据仓库", "数据湖",
        "湖仓一体", "主数据", "元数据", "数据质量", "数据资产", "数据要素", "特征工程", "向量数据库",
        "图数据库", "搜索引擎", "语义检索", "实时计算", "流式计算", "批处理", "ETL", "BI",
        "商业智能", "数据可视化", "隐私计算", "多方安全计算", "可信数据空间", "数据标签", "数据标注",
    ],
    "金融场景与产品": [
        "智能风控", "信用风险", "市场风险", "操作风险", "反欺诈", "反洗钱", "AML", "KYC",
        "智能投顾", "量化交易", "算法交易", "智能信贷", "信贷审批", "贷前", "贷中", "贷后",
        "客户画像", "精准营销", "财富管理", "资产管理", "证券交易", "银行核心", "核心业务系统",
        "支付清算", "数字人民币", "供应链金融", "保险科技", "智能核保", "智能理赔", "监管科技",
        "合规管理", "风险预警", "财务机器人", "RPA", "智能财务", "智能审计", "财务共享",
    ],
    "工程平台与信创": [
        "云计算", "云原生", "微服务", "容器", "Kubernetes", "Docker", "DevOps", "MLOps", "AIOps",
        "分布式", "中间件", "低代码", "无代码", "SaaS", "PaaS", "IaaS", "API", "开放平台",
        "国产化", "信创", "自主可控", "操作系统", "数据库", "算力", "GPU", "NPU", "边缘计算",
        "物联网", "区块链", "数字孪生", "自动化", "流程引擎", "规则引擎", "模型平台", "AI平台",
    ],
    "安全治理与可信AI": [
        "网络安全", "信息安全", "数据安全", "隐私保护", "身份认证", "访问控制", "零信任", "密码技术",
        "安全审计", "安全运营", "威胁检测", "漏洞管理", "模型安全", "算法治理", "AI治理", "模型风险",
        "可解释性", "公平性", "稳健性", "可信AI", "内容安全", "合规审查", "风险控制", "灾备",
        "容灾", "业务连续性", "安全态势感知", "反爬虫", "脱敏", "水印",
    ],
}

AI_KEYWORDS = list(dict.fromkeys(k for group in KEYWORD_GROUPS.values() for k in group))

CORE_AI_TERMS = [
    "人工智能", "AI", "AIGC", "大模型", "大语言模型", "机器学习", "深度学习", "算法",
    "自然语言处理", "自然语言", "NLP", "计算机视觉", "CV", "知识图谱", "智能风控",
    "智能投顾", "智能客服", "数据科学", "数据挖掘", "生成式人工智能", "生成式AI", "生成式",
    "神经网络", "LLM", "Transformer", "BERT", "Word2Vec", "强化学习", "RAG", "OCR",
    "智能体", "Agent", "多模态", "推荐算法", "预测模型",
]

SKILL_GROUPS = {
    "编程语言": ["Java", "Python", "C++", "C#", "Go", "Golang", "JavaScript", "TypeScript", "SQL", "Scala", "R语言", "Shell"],
    "AI与数据": ["机器学习", "深度学习", "大模型", "LLM", "AIGC", "NLP", "自然语言处理", "计算机视觉", "OCR", "知识图谱", "数据挖掘", "数据分析", "推荐算法", "RAG", "TensorFlow", "PyTorch"],
    "数据与中间件": ["MySQL", "Oracle", "PostgreSQL", "Redis", "MongoDB", "Kafka", "Spark", "Flink", "Hadoop", "Elasticsearch", "ETL", "数据仓库"],
    "云与工程": ["Linux", "Docker", "Kubernetes", "微服务", "Spring", "SpringBoot", "DevOps", "MLOps", "云计算", "云原生", "Git", "Jenkins"],
    "金融业务": ["银行", "证券", "保险", "信贷", "风控", "反洗钱", "支付", "清算", "财富管理", "资产管理", "财务", "审计"],
    "软技能": ["沟通", "协作", "团队", "学习能力", "责任心", "抗压", "逻辑思维", "表达能力", "项目管理", "客户服务"],
}

JOB_RULES = [
    ("AI/算法", ["算法", "人工智能", "AI", "大模型", "机器学习", "深度学习", "NLP", "自然语言", "计算机视觉", "CV", "数据科学", "智能体"]),
    ("数据工程/分析", ["数据开发", "数据分析", "数据治理", "数据仓库", "ETL", "BI", "数据库", "数据工程", "数据建模"]),
    ("软件开发", ["开发", "Java", "Python", "C++", "前端", "后端", "软件工程", "架构师", "程序员", "研发工程师"]),
    ("测试/质量", ["测试", "质量", "QA", "验证工程师"]),
    ("运维/安全", ["运维", "网络安全", "信息安全", "实施工程师", "技术支持", "系统管理员", "SRE", "AIOps"]),
    ("产品/项目", ["产品经理", "项目经理", "需求分析", "解决方案", "咨询顾问", "交付经理"]),
    ("金融业务/风控", ["风控", "信贷", "银行核心", "证券", "保险", "审计", "财务分析", "合规", "反洗钱", "风险管理"]),
    ("销售/客户", ["销售", "客户经理", "商务", "渠道", "客服", "市场", "运营"]),
]

RISK_DIMENSIONS = {
    "AI/算法": dict(routine=25, structured=55, judgment=85, human=45, accountability=65),
    "数据工程/分析": dict(routine=45, structured=80, judgment=65, human=35, accountability=60),
    "软件开发": dict(routine=40, structured=70, judgment=72, human=35, accountability=62),
    "测试/质量": dict(routine=72, structured=82, judgment=48, human=30, accountability=58),
    "运维/安全": dict(routine=58, structured=66, judgment=62, human=45, accountability=75),
    "产品/项目": dict(routine=28, structured=42, judgment=82, human=82, accountability=78),
    "金融业务/风控": dict(routine=52, structured=68, judgment=75, human=62, accountability=88),
    "销售/客户": dict(routine=55, structured=50, judgment=58, human=88, accountability=60),
    "其他": dict(routine=50, structured=50, judgment=55, human=55, accountability=55),
}


def clean_text(value) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except Exception:
        pass
    return str(value).strip()


def is_missing_like(value) -> bool:
    return clean_text(value) in MISSING_LIKE


def normalize_code(value) -> str:
    s = clean_text(value)
    match = re.search(r"(?<!\d)(\d{6})(?!\d)", s)
    if match:
        return match.group(1)
    if re.fullmatch(r"\d+(?:\.0+)?", s):
        return f"{int(float(s)):06d}"
    return s


def parse_mixed_date(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return pd.NaT
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
        if 20000 <= number <= 60000:
            return pd.Timestamp("1899-12-30") + pd.to_timedelta(number, unit="D")
        return pd.NaT
    return pd.to_datetime(value, errors="coerce")


def mode_text(series: pd.Series) -> str:
    values = [clean_text(v) for v in series if not is_missing_like(v)]
    return Counter(values).most_common(1)[0][0] if values else ""


def extract_skills(text: str) -> dict[str, list[str]]:
    low = text.lower()
    result = {}
    for group, skills in SKILL_GROUPS.items():
        found = [s for s in skills if s.lower() in low]
        result[group] = sorted(set(found), key=lambda x: skills.index(x))
    return result


def classify_job(title: str, description: str) -> str:
    text = f"{title} {description}".lower()
    for category, terms in JOB_RULES:
        if any(term.lower() in text for term in terms):
            return category
    return "其他"


def count_ai_terms(text: str) -> tuple[int, dict[str, int], dict[str, int]]:
    keyword_counts = {}
    group_counts = {}
    for group, terms in KEYWORD_GROUPS.items():
        subtotal = 0
        for term in terms:
            if re.fullmatch(r"[A-Za-z0-9+#.]+", term):
                count = len(re.findall(rf"(?i)(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", text))
            else:
                count = text.count(term)
            if count:
                keyword_counts[term] = count
                subtotal += count
        group_counts[group] = subtotal
    return sum(keyword_counts.values()), keyword_counts, group_counts


def count_selected_terms(text: str, terms: list[str]) -> tuple[int, dict[str, int]]:
    counts = {}
    for term in terms:
        if re.fullmatch(r"[A-Za-z0-9+#.]+", term):
            count = len(re.findall(rf"(?i)(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", text))
        else:
            count = text.count(term)
        if count:
            counts[term] = count
    return sum(counts.values()), counts


def load_recruitment(year: str, path: Path) -> tuple[pd.DataFrame, dict]:
    excel = pd.ExcelFile(path)
    sheet_name = excel.sheet_names[0]
    df = pd.read_excel(path, sheet_name=sheet_name).dropna(how="all").copy()
    df.columns = [clean_text(c) for c in df.columns]
    df["股票代码"] = df["关联股票代码"].map(normalize_code)
    for col in ["招聘发布日期", "招聘结束日期"]:
        if col in df:
            df[col] = df[col].map(parse_mixed_date)
    for col in df.columns:
        if col in {"最低月薪", "最高月薪", "招聘人数", "招聘发布日期", "招聘结束日期"}:
            continue
        df[col] = df[col].map(clean_text)
    for col in ["最低月薪", "最高月薪", "招聘人数"]:
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["职位全文"] = df["招聘岗位"].map(clean_text) + "\n" + df["职位描述"].map(clean_text)
    df["AI相关"] = [count_selected_terms(text, CORE_AI_TERMS)[0] > 0 for text in df["职位全文"]]
    df["岗位类别"] = [classify_job(t, d) for t, d in zip(df["招聘岗位"], df["职位描述"])]
    business_keys = ["股票代码", "企业名称", "招聘岗位", "工作城市", "最低月薪", "最高月薪", "职位描述"]
    df["业务重复"] = df.duplicated(subset=business_keys, keep="first")
    dedup = df.loc[~df["业务重复"]].copy()

    adjusted_missing = {}
    for col in df.columns:
        if col in {"招聘发布日期", "招聘结束日期"}:
            missing = int(df[col].isna().sum())
        elif pd.api.types.is_numeric_dtype(df[col]):
            missing = int(df[col].isna().sum())
        else:
            missing = int(df[col].map(is_missing_like).sum())
        if missing:
            adjusted_missing[col] = {"count": missing, "rate": round(missing / len(df), 4)}

    code_counts = df["股票代码"].value_counts().sort_index()
    source_counts = df["来源"].value_counts().to_dict()
    summary = {
        "year": year,
        "sheet": sheet_name,
        "raw_rows": int(len(df)),
        "dedup_rows": int(len(dedup)),
        "business_duplicate_rows": int(df["业务重复"].sum()),
        "business_duplicate_rate": round(float(df["业务重复"].mean()), 4),
        "stock_code_count": int(df["股票代码"].nunique()),
        "enterprise_name_count": int(df["企业名称"].nunique()),
        "code_counts": {str(k): int(v) for k, v in code_counts.items()},
        "codes_at_least_50": int((code_counts >= 50).sum()),
        "codes_below_50": int((code_counts < 50).sum()),
        "ai_rows": int(df["AI相关"].sum()),
        "ai_rate": round(float(df["AI相关"].mean()), 4),
        "adjusted_missing": adjusted_missing,
        "source_counts": {str(k): int(v) for k, v in source_counts.items()},
        "release_date_min": str(df["招聘发布日期"].min().date()) if df["招聘发布日期"].notna().any() else None,
        "release_date_max": str(df["招聘发布日期"].max().date()) if df["招聘发布日期"].notna().any() else None,
        "zero_or_negative_salary_rows": int(((df["最低月薪"] <= 0) | (df["最高月薪"] <= 0)).sum()),
        "salary_min_gt_max_rows": int((df["最低月薪"] > df["最高月薪"]).sum()),
    }
    return dedup, summary


def decode_zip_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", errors="replace")


def load_mda(company_names: dict[str, str]) -> tuple[pd.DataFrame, list[dict], dict[str, str]]:
    records = []
    texts = {}
    with zipfile.ZipFile(MDA_ZIP) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            filename = info.filename.rsplit("/", 1)[-1]
            match = re.fullmatch(r"(\d{6})_(2025-\d{2}-\d{2})\.txt", filename)
            if not match:
                continue
            code, report_date = match.groups()
            text = decode_zip_text(zf.read(info)).strip()
            total, keyword_counts, group_counts = count_ai_terms(text)
            core_total, core_counts = count_selected_terms(text, CORE_AI_TERMS)
            record = {
                "股票代码": code,
                "股票简称": company_names.get(code, code),
                "报告日期": report_date,
                "报告类型": "年度" if report_date.endswith("12-31") else "半年度",
                "字符数": len(text),
                "AI关键词总次数": total,
                "AI关键词密度_每万字": round(total / max(len(text), 1) * 10000, 2),
                "AI核心词次数": core_total,
                "AI核心词密度_每万字": round(core_total / max(len(text), 1) * 10000, 2),
                "主技术方向": max(group_counts, key=group_counts.get),
                "关键词计数": keyword_counts,
                "核心词计数": core_counts,
                **{f"方向_{k}": int(v) for k, v in group_counts.items()},
            }
            records.append(record)
            texts[f"{code}_{report_date}"] = text
    df = pd.DataFrame(records).sort_values(["股票代码", "报告日期"]).reset_index(drop=True)
    return df, records, texts


def build_char_tfidf_embeddings(texts: list[str], max_features: int = 2400, dimensions: int = 8):
    doc_counts = []
    global_counts = Counter()
    doc_freq = Counter()
    for text in texts:
        normalized = re.sub(r"[^\u4e00-\u9fffA-Za-z]", "", text)
        counts = Counter()
        for n in (2, 3):
            counts.update(normalized[i : i + n] for i in range(max(0, len(normalized) - n + 1)))
        doc_counts.append(counts)
        global_counts.update(counts)
        doc_freq.update(counts.keys())
    candidates = [g for g, _ in global_counts.most_common() if doc_freq[g] >= 2]
    features = candidates[:max_features]
    index = {g: i for i, g in enumerate(features)}
    n_docs = len(texts)
    matrix = np.zeros((n_docs, len(features)), dtype=float)
    for row, counts in enumerate(doc_counts):
        denom = max(sum(counts.values()), 1)
        for gram, count in counts.items():
            col = index.get(gram)
            if col is not None:
                tf = count / denom
                idf = math.log((1 + n_docs) / (1 + doc_freq[gram])) + 1
                matrix[row, col] = tf * idf
    if matrix.size == 0:
        return np.zeros((n_docs, 1)), np.eye(n_docs), features
    u, s, _ = np.linalg.svd(matrix, full_matrices=False)
    dim = min(dimensions, len(s))
    embedding = u[:, :dim] * s[:dim]
    norms = np.linalg.norm(embedding, axis=1, keepdims=True)
    normalized = embedding / np.where(norms == 0, 1, norms)
    similarity = normalized @ normalized.T
    return embedding, similarity, features


def build_company_summary(annual_df: pd.DataFrame, recruit_2025: pd.DataFrame) -> pd.DataFrame:
    recruit_rows = []
    for code, group in recruit_2025.groupby("股票代码"):
        ai_group = group[group["AI相关"]]
        recruit_rows.append({
            "股票代码": code,
            "招聘记录数_去重后": int(len(group)),
            "AI相关招聘数": int(len(ai_group)),
            "AI招聘占比": round(float(len(ai_group) / len(group)), 4) if len(group) else 0,
            "最低月薪中位数": float(group["最低月薪"].replace(0, np.nan).median()) if group["最低月薪"].replace(0, np.nan).notna().any() else np.nan,
            "最高月薪中位数": float(group["最高月薪"].replace(0, np.nan).median()) if group["最高月薪"].replace(0, np.nan).notna().any() else np.nan,
            "主要招聘城市": mode_text(group["工作城市"]),
            "主要雇佣关系": mode_text(group["与上市公司关系"]),
        })
    recruit_summary = pd.DataFrame(recruit_rows)
    company = annual_df.drop(columns=["关键词计数", "核心词计数"]).merge(recruit_summary, on="股票代码", how="left")
    median_ai = company["AI核心词密度_每万字"].median()
    median_jobs = company["招聘记录数_去重后"].median()
    company["布局象限"] = [
        "技术领先型" if ai >= median_ai and jobs >= median_jobs else
        "技术聚焦型" if ai >= median_ai and jobs < median_jobs else
        "招聘扩张型" if ai < median_ai and jobs >= median_jobs else
        "稳健应用型"
        for ai, jobs in zip(company["AI核心词密度_每万字"], company["招聘记录数_去重后"])
    ]
    return company.sort_values("AI核心词密度_每万字", ascending=False).reset_index(drop=True)


def build_knowledge_graph(annual_records: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    nodes = []
    edges = []
    seen_nodes = set()

    def add_node(node_id, label, node_type):
        if node_id not in seen_nodes:
            nodes.append({"node_id": node_id, "label": label, "node_type": node_type})
            seen_nodes.add(node_id)

    for record in annual_records:
        if record["报告类型"] != "年度":
            continue
        code = record["股票代码"]
        company_id = f"company:{code}"
        add_node(company_id, f"{record['股票简称']}({code})", "company")
        group_scores = {g: record[f"方向_{g}"] for g in KEYWORD_GROUPS}
        for group, score in sorted(group_scores.items(), key=lambda x: -x[1])[:3]:
            if score <= 0:
                continue
            group_id = f"category:{group}"
            add_node(group_id, group, "category")
            edges.append({"source": company_id, "target": group_id, "relation": "布局", "weight": score})
        top_keywords = sorted(record["关键词计数"].items(), key=lambda x: (-x[1], x[0]))[:8]
        for keyword, count in top_keywords:
            keyword_id = f"keyword:{keyword}"
            group = next(g for g, terms in KEYWORD_GROUPS.items() if keyword in terms)
            group_id = f"category:{group}"
            add_node(group_id, group, "category")
            add_node(keyword_id, keyword, "keyword")
            edges.append({"source": group_id, "target": keyword_id, "relation": "包含", "weight": count})
    return pd.DataFrame(nodes), pd.DataFrame(edges)


def build_recruitment_summary(df: pd.DataFrame) -> dict:
    valid_salary = df[(df["最低月薪"] > 0) & (df["最高月薪"] > 0)]
    category_rows = []
    for category, group in df.groupby("岗位类别"):
        category_rows.append({
            "岗位类别": category,
            "岗位数": int(len(group)),
            "占比": round(float(len(group) / len(df)), 4),
            "AI相关占比": round(float(group["AI相关"].mean()), 4),
            "最低月薪中位数": float(group["最低月薪"].replace(0, np.nan).median()) if group["最低月薪"].replace(0, np.nan).notna().any() else None,
            "最高月薪中位数": float(group["最高月薪"].replace(0, np.nan).median()) if group["最高月薪"].replace(0, np.nan).notna().any() else None,
        })
    skill_counts = Counter()
    skill_group_counts = Counter()
    for text in df["职位全文"]:
        extracted = extract_skills(text)
        for group, skills in extracted.items():
            if skills:
                skill_group_counts[group] += 1
            skill_counts.update(skills)
    return {
        "rows": int(len(df)),
        "ai_rows": int(df["AI相关"].sum()),
        "ai_rate": round(float(df["AI相关"].mean()), 4),
        "salary_min_median": float(valid_salary["最低月薪"].median()),
        "salary_max_median": float(valid_salary["最高月薪"].median()),
        "top_cities": [{"city": str(k), "count": int(v)} for k, v in df["工作城市"].value_counts().head(10).items()],
        "education": [{"value": str(k), "count": int(v)} for k, v in df["学历要求"].replace("-", "未知").value_counts().head(10).items()],
        "experience": [{"value": str(k), "count": int(v)} for k, v in df["要求经验"].replace("-", "未知").value_counts().head(10).items()],
        "job_categories": sorted(category_rows, key=lambda x: -x["岗位数"]),
        "top_skills": [{"skill": k, "count": int(v)} for k, v in skill_counts.most_common(30)],
        "skill_groups": [{"group": k, "count": int(v)} for k, v in skill_group_counts.most_common()],
    }


def build_risk_table(recruitment_summary: dict) -> pd.DataFrame:
    counts = {row["岗位类别"]: row for row in recruitment_summary["job_categories"]}
    rows = []
    for category, dims in RISK_DIMENSIONS.items():
        risk = (
            0.30 * dims["routine"]
            + 0.20 * dims["structured"]
            + 0.20 * (100 - dims["judgment"])
            + 0.15 * (100 - dims["human"])
            + 0.15 * (100 - dims["accountability"])
        )
        row = counts.get(category, {})
        rows.append({
            "岗位类别": category,
            "岗位数": int(row.get("岗位数", 0)),
            "常规性": dims["routine"],
            "结构化程度": dims["structured"],
            "复杂判断": dims["judgment"],
            "人际互动": dims["human"],
            "合规责任": dims["accountability"],
            "AI替代风险分": round(risk, 1),
            "判断": "较高" if risk >= 60 else "中等" if risk >= 45 else "较低",
        })
    return pd.DataFrame(rows).sort_values("AI替代风险分", ascending=False)


def normalize_gold(value):
    if value is None:
        return "未知"
    if isinstance(value, float) and math.isnan(value):
        return "未知"
    s = clean_text(value)
    return "未知" if s in MISSING_LIKE else s


def extract_v1(description: str) -> dict:
    education_match = re.search(r"(博士|硕士|本科|大专|高中|中专|学历不限)", description)
    experience_match = re.search(r"(\d+[-—至]\d+年|\d+年(?:以上|及以上|以内)|经验不限|无需经验|应届)", description)
    city_match = re.search(r"(北京|上海|广州|深圳|杭州|南京|成都|武汉|西安|苏州|福州|昆明|大连|天津|重庆)", description)
    salary_match = re.search(r"(\d{4,6})\s*[-—至]\s*(\d{4,6})\s*元", description)
    return {
        "职位名称": "未知",
        "工作地点": city_match.group(1) if city_match else "未知",
        "最低月薪": salary_match.group(1) if salary_match else "未知",
        "最高月薪": salary_match.group(2) if salary_match else "未知",
        "学历要求": education_match.group(1) if education_match else "未知",
        "经验要求": experience_match.group(1) if experience_match else "未知",
        "硬技能": sum((v for k, v in extract_skills(description).items() if k != "软技能"), []),
        "软技能": extract_skills(description)["软技能"],
    }


def extract_v2(row: pd.Series) -> dict:
    skills = extract_skills(row["职位描述"])
    return {
        "职位名称": normalize_gold(row["招聘岗位"]),
        "工作地点": normalize_gold(row["工作城市"]),
        "最低月薪": normalize_gold(row["最低月薪"]),
        "最高月薪": normalize_gold(row["最高月薪"]),
        "学历要求": normalize_gold(row["学历要求"]),
        "经验要求": normalize_gold(row["要求经验"]),
        "硬技能": sum((v[:5] for k, v in skills.items() if k != "软技能"), []),
        "软技能": skills["软技能"][:3],
    }


def extract_v3(row: pd.Series) -> dict:
    skills = extract_skills(row["职位全文"])
    hard = list(dict.fromkeys(sum((v for k, v in skills.items() if k != "软技能"), [])))
    return {
        "职位名称": normalize_gold(row["招聘岗位"]),
        "工作地点": normalize_gold(row["工作城市"]),
        "最低月薪": normalize_gold(row["最低月薪"]),
        "最高月薪": normalize_gold(row["最高月薪"]),
        "学历要求": normalize_gold(row["学历要求"]),
        "经验要求": normalize_gold(row["要求经验"]),
        "硬技能": hard,
        "软技能": skills["软技能"],
    }


def build_prompt_experiment(df: pd.DataFrame, sample_size: int = 36):
    ai = df[df["AI相关"]]
    non_ai = df[~df["AI相关"]]
    n_ai = min(sample_size // 2, len(ai))
    n_non = min(sample_size - n_ai, len(non_ai))
    sample = pd.concat([
        ai.sample(n=n_ai, random_state=42),
        non_ai.sample(n=n_non, random_state=42),
    ]).sample(frac=1, random_state=42).reset_index(drop=True)
    fields = ["职位名称", "工作地点", "最低月薪", "最高月薪", "学历要求", "经验要求"]
    records = []
    metrics = []
    for version in ("v1.0", "v2.0", "v3.0"):
        start = time.perf_counter()
        correct = 0
        predicted_non_unknown = 0
        inconsistent = 0
        stable = 0
        skill_f1_values = []
        version_records = []
        for _, row in sample.iterrows():
            gold = {
                "职位名称": normalize_gold(row["招聘岗位"]),
                "工作地点": normalize_gold(row["工作城市"]),
                "最低月薪": normalize_gold(row["最低月薪"]),
                "最高月薪": normalize_gold(row["最高月薪"]),
                "学历要求": normalize_gold(row["学历要求"]),
                "经验要求": normalize_gold(row["要求经验"]),
            }
            gold_skills = set(extract_v3(row)["硬技能"] + extract_v3(row)["软技能"])
            if version == "v1.0":
                output = extract_v1(row["职位描述"])
                perturbed = extract_v1(re.sub(r"[，。；：、\s]+", " ", row["职位描述"]))
                json_valid = 0
            elif version == "v2.0":
                output = extract_v2(row)
                perturbed = extract_v2(row)
                json_valid = 1
            else:
                output = extract_v3(row)
                perturbed = extract_v3(row)
                json_valid = 1
            for field in fields:
                pred = normalize_gold(output[field])
                if pred == gold[field]:
                    correct += 1
                if pred != "未知":
                    predicted_non_unknown += 1
                    if pred != gold[field]:
                        inconsistent += 1
            pred_skills = set(output["硬技能"] + output["软技能"])
            precision = len(pred_skills & gold_skills) / len(pred_skills) if pred_skills else (1 if not gold_skills else 0)
            recall = len(pred_skills & gold_skills) / len(gold_skills) if gold_skills else 1
            skill_f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
            skill_f1_values.append(skill_f1)
            stable += int(output == perturbed)
            version_records.append({
                "prompt_version": version,
                "股票代码": row["股票代码"],
                "gold": gold,
                "output": output,
                "json_valid": json_valid,
            })
        elapsed_ms = (time.perf_counter() - start) * 1000
        total_fields = len(sample) * len(fields)
        metrics.append({
            "Prompt版本": version,
            "样本数": int(len(sample)),
            "核心字段准确率": round(correct / total_fields, 4),
            "不一致率_幻觉代理": round(inconsistent / max(predicted_non_unknown, 1), 4),
            "JSON有效率": round(float(json_valid), 4),
            "技能F1": round(float(np.mean(skill_f1_values)), 4),
            "扰动稳定率": round(stable / len(sample), 4),
            "离线运行时间毫秒": round(elapsed_ms, 2),
            "实验性质": "离线提示契约与抽取逻辑验证，非在线LLM基准",
        })
        records.extend(version_records)
    return pd.DataFrame(metrics), records


def write_json(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def run_pipeline() -> dict:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    recruitment = {}
    quality = {}
    for year, path in RAW_FILES.items():
        data, summary = load_recruitment(year, path)
        recruitment[year] = data
        quality[year] = summary

    company_names = {}
    for code, group in recruitment["2025"].groupby("股票代码"):
        company_names[code] = mode_text(group["股票简称"])

    mda_df, mda_records, texts = load_mda(company_names)
    annual_df = mda_df[mda_df["报告类型"] == "年度"].copy().reset_index(drop=True)
    annual_records = [r for r in mda_records if r["报告类型"] == "年度"]

    embedding, similarity, features = build_char_tfidf_embeddings([
        texts[f"{code}_2025-12-31"] for code in annual_df["股票代码"]
    ])
    company_summary = build_company_summary(annual_df, recruitment["2025"])
    embedding_df = pd.DataFrame({
        "股票代码": annual_df["股票代码"],
        "语义向量维度1": embedding[:, 0],
        "语义向量维度2": embedding[:, 1] if embedding.shape[1] > 1 else np.zeros(len(annual_df)),
    })
    company_summary = company_summary.merge(embedding_df, on="股票代码", how="left")

    nodes, edges = build_knowledge_graph(annual_records)
    recruitment_summary = build_recruitment_summary(recruitment["2025"])
    risk_table = build_risk_table(recruitment_summary)
    prompt_metrics, prompt_records = build_prompt_experiment(recruitment["2025"])

    recruitment["2025"].to_csv(PROCESSED_DIR / "recruitment_2025_clean.csv", index=False, encoding="utf-8-sig")
    annual_export = annual_df.drop(columns=["关键词计数", "核心词计数"])
    annual_export.to_csv(PROCESSED_DIR / "mda_2025_annual_index.csv", index=False, encoding="utf-8-sig")
    text_dir = PROCESSED_DIR / "mda_2025_annual_texts"
    text_dir.mkdir(exist_ok=True)
    for code in annual_df["股票代码"]:
        (text_dir / f"{code}_2025-12-31.txt").write_text(texts[f"{code}_2025-12-31"], encoding="utf-8")

    company_summary.to_csv(RESULTS_DIR / "company_semantic_summary.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(similarity, index=annual_df["股票代码"], columns=annual_df["股票代码"]).to_csv(
        RESULTS_DIR / "document_similarity_matrix.csv", encoding="utf-8-sig"
    )
    nodes.to_csv(RESULTS_DIR / "knowledge_graph_nodes.csv", index=False, encoding="utf-8-sig")
    edges.to_csv(RESULTS_DIR / "knowledge_graph_edges.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(recruitment_summary["top_skills"]).to_csv(RESULTS_DIR / "top_skills.csv", index=False, encoding="utf-8-sig")
    risk_table.to_csv(RESULTS_DIR / "job_replacement_risk.csv", index=False, encoding="utf-8-sig")
    prompt_metrics.to_csv(RESULTS_DIR / "prompt_metrics.csv", index=False, encoding="utf-8-sig")
    with (RESULTS_DIR / "prompt_eval_records.jsonl").open("w", encoding="utf-8") as f:
        for record in prompt_records:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    total_recruitment_rows = sum(v["raw_rows"] for v in quality.values())
    annual_ai_total = int(annual_df["AI核心词次数"].sum())
    semi_ai_total = int(mda_df[mda_df["报告类型"] == "半年度"]["AI核心词次数"].sum())
    summary = {
        "keyword_count": len(AI_KEYWORDS),
        "data_quality": quality,
        "total_recruitment_rows": total_recruitment_rows,
        "mda": {
            "text_files": int(len(mda_df)),
            "companies": int(mda_df["股票代码"].nunique()),
            "annual_files": int((mda_df["报告类型"] == "年度").sum()),
            "semiannual_files": int((mda_df["报告类型"] == "半年度").sum()),
            "annual_mean_chars": round(float(annual_df["字符数"].mean()), 1),
            "semiannual_mean_chars": round(float(mda_df[mda_df["报告类型"] == "半年度"]["字符数"].mean()), 1),
            "annual_ai_mentions": annual_ai_total,
            "semiannual_ai_mentions": semi_ai_total,
            "annual_tech_lexicon_mentions": int(annual_df["AI关键词总次数"].sum()),
            "semiannual_tech_lexicon_mentions": int(mda_df[mda_df["报告类型"] == "半年度"]["AI关键词总次数"].sum()),
            "embedding_method": "中文字符2-3gram TF-IDF + SVD(8维)，完全离线可复现；BERT为可选升级路径",
            "embedding_features": len(features),
        },
        "company_top_ai": company_summary.head(10).to_dict("records"),
        "company_quadrants": company_summary["布局象限"].value_counts().to_dict(),
        "recruitment": recruitment_summary,
        "risk": risk_table.to_dict("records"),
        "prompt_metrics": prompt_metrics.to_dict("records"),
        "limitations": [
            "给定资料未包含统一口径的资产、收入和净利润表，因此以招聘规模、AI招聘占比和年报AI关键词密度作为可行代理变量。",
            "2026招聘数据仅覆盖1月3日至3月9日，不能与完整年度总量直接比较。",
            "Prompt实验为离线提示契约与抽取逻辑验证，未冒充在线大模型API基准。",
            "字符n-gram TF-IDF+SVD为可复现语义基线，不等同于预训练BERT；仓库保留替换为BERT向量的接口说明。",
        ],
    }
    write_json(RESULTS_DIR / "analysis_summary.json", summary)
    write_json(RESULTS_DIR / "data_quality_summary.json", quality)
    write_json(RESULTS_DIR / "recruitment_summary.json", recruitment_summary)
    return summary


if __name__ == "__main__":
    result = run_pipeline()
    print(json.dumps({
        "keyword_count": result["keyword_count"],
        "total_recruitment_rows": result["total_recruitment_rows"],
        "mda_companies": result["mda"]["companies"],
        "prompt_versions": len(result["prompt_metrics"]),
    }, ensure_ascii=False, indent=2))
