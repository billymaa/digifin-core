import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { vizInstance, sharpImage } from "./graph_imports.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..");
const resultsDir = path.join(root, "results");
const figuresDir = path.join(root, "figures");

function parseCsv(text) {
  const rows = [];
  let row = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === '"') {
      if (quoted && text[i + 1] === '"') { cell += '"'; i++; }
      else quoted = !quoted;
    } else if (c === "," && !quoted) {
      row.push(cell); cell = "";
    } else if ((c === "\n" || c === "\r") && !quoted) {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(cell); cell = "";
      if (row.some((x) => x !== "")) rows.push(row);
      row = [];
    } else cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  const headers = rows[0].map((x) => x.replace(/^\uFEFF/, ""));
  return rows.slice(1).map((r) => Object.fromEntries(headers.map((h, i) => [h, r[i] ?? ""])));
}

const companies = parseCsv(await fs.readFile(path.join(resultsDir, "company_semantic_summary.csv"), "utf8"))
  .sort((a, b) => Number(b["AI核心词密度_每万字"]) - Number(a["AI核心词密度_每万字"]))
  .slice(0, 8);
const edges = parseCsv(await fs.readFile(path.join(resultsDir, "knowledge_graph_edges.csv"), "utf8"));
const nodes = parseCsv(await fs.readFile(path.join(resultsDir, "knowledge_graph_nodes.csv"), "utf8"));
const nodeLabel = new Map(nodes.map((n) => [n.node_id, n.label]));
const companyIds = new Set(companies.map((c) => `company:${c["股票代码"]}`));
const companyEdges = edges.filter((e) => companyIds.has(e.source) && e.target.startsWith("category:"));
const categories = new Set(companyEdges.map((e) => e.target));
const keywordEdges = [];
for (const category of categories) {
  const top = edges
    .filter((e) => e.source === category && e.target.startsWith("keyword:"))
    .sort((a, b) => Number(b.weight) - Number(a.weight))
    .slice(0, 2);
  keywordEdges.push(...top);
}

function esc(s) { return String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"'); }
const dot = [];
dot.push('digraph G {');
dot.push('graph [rankdir=LR, bgcolor="white", pad="0.2", nodesep="0.32", ranksep="0.55", splines=spline];');
dot.push('node [fontname="Microsoft YaHei", fontsize=14, color="#B8BCC4", penwidth=1.2];');
dot.push('edge [color="#8ABDEB", penwidth=1.6, arrowsize=0.55];');
for (const c of companies) {
  const id = `company:${c["股票代码"]}`;
  const label = `${c["股票简称"]}\n${c["股票代码"]}`;
  dot.push(`"${esc(id)}" [label="${esc(label)}", shape=box, style="rounded,filled", fillcolor="#F5F7FA", color="#3D8DFF"];`);
}
for (const category of categories) {
  dot.push(`"${esc(category)}" [label="${esc(nodeLabel.get(category) || category.replace('category:', ''))}", shape=ellipse, style=filled, fillcolor="#D0EDFA", color="#6DCBF4"];`);
}
for (const e of keywordEdges) {
  dot.push(`"${esc(e.target)}" [label="${esc(nodeLabel.get(e.target) || e.target.replace('keyword:', ''))}", shape=plain, fontcolor="#4A5568", fontsize=12];`);
}
for (const e of companyEdges) {
  const weight = Math.min(4.2, 1 + Math.log1p(Number(e.weight || 1)) / 2);
  dot.push(`"${esc(e.source)}" -> "${esc(e.target)}" [penwidth=${weight.toFixed(2)}];`);
}
for (const e of keywordEdges) {
  dot.push(`"${esc(e.source)}" -> "${esc(e.target)}" [color="#B8BCC4", penwidth=1.0];`);
}
dot.push('}');

await fs.mkdir(figuresDir, { recursive: true });
const viz = await vizInstance();
const svg = viz.renderString(dot.join("\n"), { format: "svg", engine: "dot" });
await fs.writeFile(path.join(figuresDir, "knowledge_graph.svg"), svg, "utf8");
await sharpImage(Buffer.from(svg)).resize({ width: 1800, height: 1000, fit: "contain", background: "white" }).png().toFile(path.join(figuresDir, "knowledge_graph.png"));
await fs.writeFile(path.join(resultsDir, "knowledge_graph.dot"), dot.join("\n"), "utf8");
console.log(JSON.stringify({ companies: companies.length, categories: categories.size, keywordEdges: keywordEdges.length }));
