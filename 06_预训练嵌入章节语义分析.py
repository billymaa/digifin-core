"""本地预训练嵌入分析：准备章节文本并汇总浏览器推理结果。

模型推理由 Transformers.js 在本机浏览器中执行，不调用计费 API。运行方式：

1. python src/06_预训练嵌入章节语义分析.py --prepare
2. 在浏览器运行 work/预训练嵌入运行器.html，保存原始向量 JSON
3. python src/06_预训练嵌入章节语义分析.py --postprocess <原始向量JSON>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd


REPO = Path(__file__).resolve().parents[1]
TEXT_DIR = REPO / "data" / "processed" / "mda_2025_annual_texts"
INDEX_PATH = REPO / "data" / "processed" / "mda_2025_annual_index.csv"
RESULTS = REPO / "results"
WORK = REPO / "work"
PREPARED = WORK / "预训练嵌入输入.json"

MODEL_ID = "Xenova/paraphrase-multilingual-MiniLM-L12-v2"
BASE_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
VECTOR_DIM = 384
CHUNK_CHARS = 108
CHUNKS_PER_SECTION = 4

SECTION_RULES = {
    "业务概要": {
        "aliases": [
            "报告期内公司从事的主要业务", "公司从事的主要业务", "主营业务分析",
            "主营业务", "主要业务", "业务概要", "公司业务概要",
        ],
        "keywords": ["产品", "客户", "解决方案", "业务", "服务"],
    },
    "核心竞争力": {
        "aliases": [
            "核心竞争力分析", "公司的核心竞争力", "核心竞争优势", "核心竞争力",
        ],
        "keywords": ["技术优势", "人才优势", "客户资源", "资质", "专利"],
    },
    "研发投入": {
        "aliases": [
            "研发投入情况", "研发投入", "研发费用", "研究与开发", "研发情况", "研发支出",
        ],
        "keywords": ["研发人员", "研发费用", "专利", "软件著作权", "技术创新"],
    },
}


def clean_text(text: str) -> str:
    text = text.replace("\ufeff", "").replace("\x00", "")
    return re.sub(r"\s+", "", text)


def find_first(text: str, terms: list[str]) -> tuple[int, str]:
    found = [(text.find(term), term) for term in terms if text.find(term) >= 0]
    return min(found, default=(-1, ""), key=lambda x: x[0])


def extract_section(text: str, section: str) -> tuple[str, str, str]:
    rule = SECTION_RULES[section]
    pos, matched = find_first(text, rule["aliases"])
    if pos >= 0:
        # 年报文本来自PDF抽取，章节边界常被压成一行；固定窗口比依赖换行标题更稳健。
        snippet = text[pos : pos + 1800]
        return snippet, "标题命中", matched

    keyword_positions = [(text.find(k), k) for k in rule["keywords"] if text.find(k) >= 0]
    if keyword_positions:
        pos, matched = min(keyword_positions, key=lambda x: x[0])
        start = max(0, pos - 240)
        return text[start : start + 1800], "关键词窗口", matched

    # 保留诚实的回退标记。业务概要取开头，其他章节取中段，避免伪称命中正式标题。
    start = 0 if section == "业务概要" else max(0, len(text) // 2 - 900)
    return text[start : start + 1800], "文档位置回退", "未命中"


def representative_chunks(section: str, snippet: str) -> list[str]:
    if len(snippet) <= CHUNK_CHARS:
        return [f"{section}：{snippet}"] * CHUNKS_PER_SECTION
    max_start = max(0, len(snippet) - CHUNK_CHARS)
    starts = [round(max_start * i / (CHUNKS_PER_SECTION - 1)) for i in range(CHUNKS_PER_SECTION)]
    return [f"{section}：{snippet[s:s + CHUNK_CHARS]}" for s in starts]


def prepare() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    index = pd.read_csv(INDEX_PATH, dtype={"股票代码": str})
    names = dict(zip(index["股票代码"].str.zfill(6), index["股票简称"]))
    section_rows: list[dict] = []
    inputs: list[dict] = []

    for path in sorted(TEXT_DIR.glob("*.txt")):
        code = path.stem.split("_")[0].zfill(6)
        text = clean_text(path.read_text(encoding="utf-8"))
        for section in SECTION_RULES:
            snippet, method, matched = extract_section(text, section)
            sha = hashlib.sha256(snippet.encode("utf-8")).hexdigest()
            section_rows.append({
                "股票代码": code,
                "股票简称": names.get(code, code),
                "章节": section,
                "提取方式": method,
                "命中词": matched,
                "章节窗口字符数": len(snippet),
                "文本SHA256": sha,
                "章节文本": snippet,
            })
            for idx, chunk in enumerate(representative_chunks(section, snippet), 1):
                inputs.append({
                    "id": f"{code}|{section}|{idx}",
                    "股票代码": code,
                    "股票简称": names.get(code, code),
                    "章节": section,
                    "分块序号": idx,
                    "text": chunk,
                })

    sections = pd.DataFrame(section_rows)
    if len(sections) != 90 or sections["股票代码"].nunique() != 30:
        raise ValueError(f"章节覆盖异常：{len(sections)}行、{sections['股票代码'].nunique()}家公司")
    sections.to_csv(RESULTS / "预训练嵌入_章节文本.csv", index=False, encoding="utf-8-sig")
    payload = {
        "model": MODEL_ID,
        "base_model": BASE_MODEL,
        "vector_dimension": VECTOR_DIM,
        "chunk_chars": CHUNK_CHARS,
        "chunks_per_section": CHUNKS_PER_SECTION,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "items": inputs,
    }
    PREPARED.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "companies": sections["股票代码"].nunique(),
        "sections": len(sections),
        "chunks": len(inputs),
        "methods": sections["提取方式"].value_counts().to_dict(),
        "prepared": str(PREPARED),
    }, ensure_ascii=False))


def normalize_rows(matrix: np.ndarray) -> np.ndarray:
    denom = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(denom == 0, 1.0, denom)


def simple_kmeans(matrix: np.ndarray, k: int = 4, iterations: int = 80) -> np.ndarray:
    rng = np.random.default_rng(20260731)
    centers = matrix[rng.choice(len(matrix), size=k, replace=False)].copy()
    labels = np.zeros(len(matrix), dtype=int)
    for _ in range(iterations):
        new_labels = ((matrix[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2).argmin(axis=1)
        new_centers = centers.copy()
        for j in range(k):
            members = matrix[new_labels == j]
            if len(members):
                new_centers[j] = members.mean(axis=0)
        if np.array_equal(new_labels, labels) and np.allclose(new_centers, centers):
            break
        labels, centers = new_labels, new_centers
    return labels


def postprocess(raw_path: Path) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    payload = json.loads(PREPARED.read_text(encoding="utf-8"))
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    vectors = np.asarray(raw["vectors"], dtype=float)
    items = payload["items"]
    if vectors.shape != (len(items), VECTOR_DIM):
        raise ValueError(f"向量形状异常：{vectors.shape}，预期({len(items)}, {VECTOR_DIM})")

    by_section: dict[tuple[str, str], list[np.ndarray]] = {}
    meta: dict[tuple[str, str], tuple[str, str]] = {}
    for item, vec in zip(items, vectors):
        key = (item["股票代码"], item["章节"])
        by_section.setdefault(key, []).append(vec)
        meta[key] = (item["股票简称"], item["章节"])

    rows: list[dict] = []
    section_vectors: dict[str, list[tuple[str, str, np.ndarray]]] = {s: [] for s in SECTION_RULES}
    for (code, section), vecs in sorted(by_section.items()):
        vec = np.mean(np.vstack(vecs), axis=0)
        vec = vec / max(np.linalg.norm(vec), 1e-12)
        name = meta[(code, section)][0]
        section_vectors[section].append((code, name, vec))
        rows.append({"股票代码": code, "股票简称": name, "章节": section, "向量": vec.tolist()})

    (RESULTS / "预训练嵌入_章节向量.json").write_text(
        json.dumps({"model": MODEL_ID, "dimension": VECTOR_DIM, "rows": rows}, ensure_ascii=False),
        encoding="utf-8",
    )

    pair_rows: list[dict] = []
    section_metrics: dict[str, dict] = {}
    coord_rows: list[dict] = []
    for section, entries in section_vectors.items():
        codes = [x[0] for x in entries]
        names = [x[1] for x in entries]
        matrix = normalize_rows(np.vstack([x[2] for x in entries]))
        sim = matrix @ matrix.T
        upper = sim[np.triu_indices_from(sim, 1)]
        candidates = []
        for i in range(len(entries)):
            for j in range(i + 1, len(entries)):
                candidates.append((float(sim[i, j]), i, j))
        candidates.sort(reverse=True)
        for rank, (score, i, j) in enumerate(candidates[:10], 1):
            pair_rows.append({
                "章节": section, "排名": rank,
                "公司A代码": codes[i], "公司A": names[i],
                "公司B代码": codes[j], "公司B": names[j],
                "余弦相似度": score,
            })

        centered = matrix - matrix.mean(axis=0, keepdims=True)
        _, singular, vt = np.linalg.svd(centered, full_matrices=False)
        coords = centered @ vt[:2].T
        denom = float((singular ** 2).sum()) or 1.0
        explained = [float(singular[i] ** 2 / denom) for i in range(2)]
        for i in range(len(entries)):
            coord_rows.append({
                "股票代码": codes[i], "股票简称": names[i], "章节": section,
                "坐标1": float(coords[i, 0]), "坐标2": float(coords[i, 1]),
            })
        section_metrics[section] = {
            "平均公司间相似度": float(upper.mean()),
            "相似度标准差": float(upper.std()),
            "最低相似度": float(upper.min()),
            "最高相似度": float(upper.max()),
            "二维解释方差": explained,
            "最相似公司对": [names[candidates[0][1]], names[candidates[0][2]]],
            "最相似公司对相似度": float(candidates[0][0]),
        }

    pd.DataFrame(pair_rows).to_csv(RESULTS / "预训练嵌入_相似公司.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(coord_rows).to_csv(RESULTS / "预训练嵌入_公司坐标.csv", index=False, encoding="utf-8-sig")

    # 将三个章节向量拼接，形成公司整体语义分组。
    company_codes = sorted({r["股票代码"] for r in rows})
    names = {r["股票代码"]: r["股票简称"] for r in rows}
    vector_lookup = {(r["股票代码"], r["章节"]): np.asarray(r["向量"], dtype=float) for r in rows}
    company_matrix = np.vstack([
        np.concatenate([vector_lookup[(code, section)] for section in SECTION_RULES])
        for code in company_codes
    ])
    company_matrix = normalize_rows(company_matrix)
    centered = company_matrix - company_matrix.mean(axis=0, keepdims=True)
    _, _, vt = np.linalg.svd(centered, full_matrices=False)
    compact = centered @ vt[:8].T
    labels = simple_kmeans(compact, k=4) + 1
    clusters = pd.DataFrame({"股票代码": company_codes, "股票简称": [names[c] for c in company_codes], "语义组": labels})
    clusters.to_csv(RESULTS / "预训练嵌入_公司分组.csv", index=False, encoding="utf-8-sig")

    section_texts = pd.read_csv(RESULTS / "预训练嵌入_章节文本.csv", dtype={"股票代码": str})
    coverage = section_texts.groupby(["章节", "提取方式"]).size().unstack(fill_value=0).to_dict(orient="index")
    summary = {
        "model": MODEL_ID,
        "base_model": BASE_MODEL,
        "license": "Apache-2.0",
        "inference": "Transformers.js浏览器本地推理（量化ONNX）；无计费API",
        "vector_dimension": VECTOR_DIM,
        "companies": 30,
        "sections": 90,
        "chunks": len(items),
        "chunks_per_section": CHUNKS_PER_SECTION,
        "chunk_chars": CHUNK_CHARS,
        "completed_at": datetime.now().isoformat(timespec="seconds"),
        "coverage": coverage,
        "section_metrics": section_metrics,
        "cluster_counts": {str(k): int(v) for k, v in clusters["语义组"].value_counts().sort_index().items()},
        "raw_runtime": raw.get("runtime", {}),
    }
    (RESULTS / "预训练嵌入_分析摘要.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({"vectors": len(rows), "pairs": len(pair_rows), "summary": str(RESULTS / '预训练嵌入_分析摘要.json')}, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--postprocess", type=Path)
    args = parser.parse_args()
    if args.prepare:
        prepare()
    elif args.postprocess:
        postprocess(args.postprocess)
    else:
        parser.error("请选择 --prepare 或 --postprocess <原始向量JSON>")


if __name__ == "__main__":
    main()
