import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { Presentation, PresentationFile } from "./node_imports.mjs";

import { buildSlide01, slide01Tokens } from "./ppt_layouts/slide-01.mjs";
import { buildSlide06, slide06Tokens } from "./ppt_layouts/slide-06.mjs";
import { buildSlide14, slide14Tokens } from "./ppt_layouts/slide-14.mjs";
import { buildSlide17, slide17Tokens } from "./ppt_layouts/slide-17.mjs";
import { buildSlide18, slide18Tokens } from "./ppt_layouts/slide-18.mjs";
import { buildSlide19, slide19Tokens } from "./ppt_layouts/slide-19.mjs";
import { buildSlide26, slide26Tokens } from "./ppt_layouts/slide-26.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "..");
const RESULTS = path.join(REPO, "results");
const FIGURES = path.join(REPO, "figures");
const DEFAULT_OUTPUT = path.resolve(REPO, "..", "10分钟演示.pptx");
const QA_DIR = path.resolve(REPO, "..", "..", "..", "work", "ppt_qa");

const NAVY = "#14213D";
const BLUE = "#2878B5";
const CYAN = "#56B4E9";
const ORANGE = "#F59E0B";
const GREEN = "#2F855A";
const RED = "#DC5A5A";
const INK = "#202735";
const MUTED = "#687386";
const LIGHT = "#F4F7FA";
const GRID = "#D8E1EA";
const FONT = "Microsoft YaHei";

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function applyFont(value) {
  if (!value || typeof value !== "object") return;
  if (Array.isArray(value.runs)) {
    for (const run of value.runs) {
      run.textStyle = { ...(run.textStyle || {}), typeface: FONT };
    }
  }
  for (const child of Object.values(value)) applyFont(child);
}

function setToken(tokens, dottedPath, value) {
  const keys = dottedPath.split(".");
  let target = tokens;
  for (let i = 0; i < keys.length - 1; i += 1) target = target[keys[i]];
  const key = keys.at(-1);
  const node = target[key];
  if (node && typeof node === "object" && Array.isArray(node.runs)) {
    if (!node.runs.length) node.runs.push({ run: value, textStyle: { typeface: FONT } });
    node.runs[0].run = value;
    node.runs[0].textStyle = { ...(node.runs[0].textStyle || {}), typeface: FONT };
    for (let i = 1; i < node.runs.length; i += 1) node.runs[i].run = "";
  } else {
    target[key] = value;
  }
}

function addNotes(slide, timing, lines, sources) {
  const sourceLines = sources.map((s) => `- ${s}`).join("\n");
  slide.speakerNotes.textFrame.setText(
    `【建议用时】${timing}\n${lines.join("\n")}\n\n[Sources]\n${sourceLines}\n[/Sources]`,
  );
  slide.speakerNotes.setVisible(true);
}

function addText(slide, text, position, style = {}) {
  const box = slide.shapes.add({
    geometry: "textbox",
    position,
    fill: "none",
    line: { style: "solid", fill: "none", width: 0 },
  });
  box.text = text;
  box.text.style = {
    typeface: FONT,
    fontSize: 22,
    color: INK,
    ...style,
  };
  return box;
}

function addManualSlide(presentation, title, kicker, number) {
  const slide = presentation.slides.add();
  slide.background.fill = "#FFFFFF";
  slide.shapes.add({
    geometry: "rect",
    position: { left: 0, top: 0, width: 1280, height: 12 },
    fill: NAVY,
    line: { style: "solid", fill: NAVY, width: 0 },
  });
  addText(slide, kicker.toUpperCase(), { left: 64, top: 42, width: 500, height: 24 },
    { fontSize: 13, bold: true, color: BLUE });
  addText(slide, title, { left: 64, top: 72, width: 1040, height: 52 },
    { fontSize: 34, bold: true, color: NAVY });
  slide.shapes.add({
    geometry: "rect",
    position: { left: 64, top: 128, width: 128, height: 5 },
    fill: BLUE,
    line: { style: "solid", fill: BLUE, width: 0 },
  });
  slide.shapes.add({
    geometry: "rect",
    position: { left: 204, top: 130, width: 1008, height: 1 },
    fill: GRID,
    line: { style: "solid", fill: GRID, width: 0 },
  });
  addText(slide, "AI金融科技上市公司的业务布局与人才需求分析",
    { left: 64, top: 677, width: 650, height: 18 }, { fontSize: 10, color: MUTED });
  addText(slide, String(number).padStart(2, "0"),
    { left: 1170, top: 674, width: 48, height: 20 }, { fontSize: 11, color: MUTED, bold: true });
  return slide;
}

function addCallout(slide, text, position, color = LIGHT) {
  slide.shapes.add({
    geometry: "roundRect",
    position,
    fill: color,
    line: { style: "solid", fill: GRID, width: 1 },
    borderRadius: "rounded-lg",
  });
  addText(slide, text,
    { left: position.left + 18, top: position.top + 12, width: position.width - 36, height: position.height - 24 },
    { fontSize: 17, bold: true, color: NAVY });
}

function chartAxis(max, unit) {
  return {
    visible: true,
    deleted: false,
    min: 0,
    max,
    majorUnit: unit,
    majorGridlines: { style: "solid", width: 1, fill: GRID },
    line: { style: "solid", width: 1, fill: GRID },
    textStyle: { typeface: FONT, fontSize: "11px", color: MUTED },
  };
}

async function loadJson(name) {
  return JSON.parse(await fs.readFile(path.join(RESULTS, name), "utf8"));
}

function parseCsv(text) {
  const lines = text.trim().split(/\r?\n/);
  const headers = lines[0].split(",");
  return lines.slice(1).map((line) => {
    const parts = [];
    let current = "";
    let quoted = false;
    for (let i = 0; i < line.length; i += 1) {
      const ch = line[i];
      if (ch === '"') quoted = !quoted;
      else if (ch === "," && !quoted) { parts.push(current); current = ""; }
      else current += ch;
    }
    parts.push(current);
    return Object.fromEntries(headers.map((h, i) => [h, parts[i] ?? ""]));
  });
}

async function writeBlob(outPath, blob) {
  await fs.writeFile(outPath, new Uint8Array(await blob.arrayBuffer()));
}

async function buildDeck(outputPath = DEFAULT_OUTPUT) {
  const summary = await loadJson("analysis_summary.json");
  const company = parseCsv(await fs.readFile(path.join(RESULTS, "company_semantic_summary.csv"), "utf8"));
  const prompt = parseCsv(await fs.readFile(path.join(RESULTS, "prompt_metrics.csv"), "utf8"));
  const risk = parseCsv(await fs.readFile(path.join(RESULTS, "job_replacement_risk.csv"), "utf8"));
  const presentation = Presentation.create({ slideSize: { width: 1280, height: 720 } });

  // 1 Cover — Codex Grid slide 01
  {
    const t = clone(slide01Tokens); applyFont(t);
    setToken(t, "title", "数字金融模拟实训 · 10分钟演示");
    setToken(t, "title2", "AI金融科技上市公司的\n业务布局与人才需求分析");
    setToken(t, "title3", "30家A股样本｜60份MD&A文本｜17,610条招聘记录｜待填写学号+待填写姓名");
    const slide = buildSlide01(presentation, t);
    addNotes(slide, "0:00—0:35", [
      "开场先说明问题：AI金融科技公司在年报中如何表达技术布局，又通过什么岗位把它落地？",
      "本项目把公司文本、招聘需求和人机协同放在同一条证据链上。",
    ], ["课程作业要求文档", "用户提供的4份原始资料"]);
  }

  // 2 Data foundation — Codex Grid slide 19
  {
    const t = clone(slide19Tokens); applyFont(t);
    setToken(t, "title", "数据底座：先把样本口径讲清楚");
    setToken(t, "body1.topic", "可复现数据基础");
    setToken(t, "body1.loremIpsumDolorSitAmetConsecteturAdipiscing", "2025年是主分析期；2024年用于质量参照，2026年仅覆盖1月3日至3月9日，不作全年总量比较。");
    setToken(t, "stat1", "30家");
    setToken(t, "stat2", "60份");
    setToken(t, "stat3", "17,610条");
    setToken(t, "body2", "A股AI金融科技样本公司");
    setToken(t, "body3", "年度/半年度MD&A文本");
    setToken(t, "body4", "2024—2026招聘原始记录");
    setToken(t, "footer1", "02");
    const slide = buildSlide19(presentation, t);
    addNotes(slide, "0:35—1:20", [
      "强调数据边界：2025年招聘有完整年度，去重后7,402条；MD&A为30家公司年度和半年度各一份。",
      "资料没有统一资产、收入、利润表，也没有公司官网产品页，所以后续公司比较采用透明的代理变量，不虚构财务结论。",
    ], ["30家公司管理层讨论与分析.zip", "30家企业招聘数据2024.xlsx", "2025年上市公司招聘信息.xlsx", "26年20家企业招聘信息汇总.xlsx"]);
  }

  // 3 Pipeline — Codex Grid slide 17
  {
    const t = clone(slide17Tokens); applyFont(t);
    setToken(t, "title", "从原始资料到可核查结论");
    setToken(t, "label1", "01"); setToken(t, "label2", "02"); setToken(t, "label3", "03");
    setToken(t, "body1.titleHere", "规范数据");
    setToken(t, "body1.loremIpsumDolorSitAmetConsecteturAdipiscing", "代码补零、Excel日期转换、缺失值与平台字段统一；按业务键去重。");
    setToken(t, "body2.titleHere", "构造证据");
    setToken(t, "body2.loremIpsumDolorSitAmetConsecteturAdipiscing", "203词技术词库、核心AI口径、字符2—3gram TF-IDF+SVD语义向量。");
    setToken(t, "body3.titleHere", "验证输出");
    setToken(t, "body3.loremIpsumDolorSitAmetConsecteturAdipiscing", "Prompt契约、JSON校验、扰动稳定性、岗位风险量表；所有指标由代码生成。");
    setToken(t, "footer1", "03");
    const slide = buildSlide17(presentation, t);
    addNotes(slide, "1:20—2:05", [
      "说明最关键的清洗：股票代码必须补到6位；2025年有大量Excel序列日期；业务重复率约15.77%。",
      "初版把数据库、Java等广义技术全部算作AI，导致高估。最终拆分为203词技术版图和核心AI识别两套口径。",
    ], ["results/data_quality_summary.json", "src/analysis_pipeline.py"]);
  }

  // 4 Annual AI density — editable chart
  {
    const top = [...company].sort((a, b) => Number(b["AI核心词密度_每万字"]) - Number(a["AI核心词密度_每万字"])).slice(0, 10);
    const slide = addManualSlide(presentation, "哪些公司在年报中最集中地讨论AI？", "2025 ANNUAL MDA", 4);
    slide.charts.add("bar", {
      position: { left: 58, top: 154, width: 780, height: 474 },
      categories: top.map((r) => r["股票简称"]),
      series: [{ name: "核心AI词密度（次/万字）", values: top.map((r) => Number(r["AI核心词密度_每万字"])), fill: BLUE }],
      hasLegend: false,
      barOptions: { direction: "bar", grouping: "clustered", gapWidth: 38 },
      dataLabels: { showValue: true, position: "outEnd" },
      xAxis: chartAxis(120, 20),
      yAxis: { visible: true, deleted: false, textStyle: { typeface: FONT, fontSize: "13px", color: INK } },
      chartFill: "#FFFFFF", chartLine: { style: "solid", width: 0, fill: "#FFFFFF" },
      plotAreaFill: { type: "none" }, plotAreaLine: { style: "solid", width: 0, fill: "#FFFFFF" },
    });
    addCallout(slide, "合合信息 108.7\n信雅达 90.1\n科蓝软件 78.5",
      { left: 874, top: 174, width: 322, height: 150 }, "#EEF4FA");
    addText(slide, "词频代表披露语言与技术关注，\n不等同于研发强度、产品收入或盈利。",
      { left: 890, top: 356, width: 284, height: 126 }, { fontSize: 20, color: INK });
    addCallout(slide, "解释纪律：只做样本内相对比较",
      { left: 874, top: 520, width: 322, height: 74 }, "#FFF7E6");
    addNotes(slide, "2:05—3:00", [
      "年报按每万字标准化。合合信息、信雅达、科蓝软件、凌志软件和中科金财居前。",
      "必须立刻补充边界：这反映披露文本中的技术关注，而不是财务表现。",
    ], ["results/company_semantic_summary.csv", "30家公司2025年年度MD&A文本"]);
  }

  // 5 Knowledge graph — image plus interpretation
  {
    const slide = addManualSlide(presentation, "把长文本压缩成可核查的产品线关系", "KNOWLEDGE GRAPH", 5);
    const graphBytes = await fs.readFile(path.join(FIGURES, "knowledge_graph.png"));
    slide.images.add({ blob: graphBytes, contentType: "image/png", alt: "公司—技术方向—关键词知识图谱",
      fit: "contain", crop: { left: 0.24, top: 0, right: 0.24, bottom: 0 },
      position: { left: 50, top: 150, width: 790, height: 500 } });
    addText(slide, "公司 → 技术方向 → 代表关键词", { left: 860, top: 164, width: 330, height: 40 }, { fontSize: 23, bold: true, color: NAVY });
    const bullets = [
      ["基础模型与算法", "AI、人工智能、机器学习"],
      ["大模型与交互", "大模型、智能体、RAG"],
      ["数据与知识工程", "大数据、知识图谱、数据治理"],
      ["工程平台与信创", "云原生、微服务、国产化"],
    ];
    let y = 224;
    for (const [head, sub] of bullets) {
      slide.shapes.add({ geometry: "roundRect", position: { left: 860, top: y, width: 330, height: 78 },
        fill: LIGHT, line: { style: "solid", fill: GRID, width: 1 }, borderRadius: "rounded-lg" });
      addText(slide, head, { left: 878, top: y + 11, width: 290, height: 26 }, { fontSize: 18, bold: true, color: BLUE });
      addText(slide, sub, { left: 878, top: y + 40, width: 290, height: 22 }, { fontSize: 14, color: MUTED });
      y += 91;
    }
    addNotes(slide, "3:00—3:55", [
      "图谱以词项命中次数作为边权，重点展示高AI密度公司与四类高频方向。",
      "它用于生成可核查候选，而不是宣称企业一定拥有某产品；正式尽调应回到年报段落和官网交叉验证。",
    ], ["results/knowledge_graph_nodes.csv", "results/knowledge_graph_edges.csv", "figures/knowledge_graph.png"]);
  }

  // 6 Comparison table — Codex Grid slide 14
  {
    const t = clone(slide14Tokens); applyFont(t);
    const top = [...company].sort((a, b) => Number(b["AI核心词密度_每万字"]) - Number(a["AI核心词密度_每万字"])).slice(0, 8);
    const table = ["公司 | AI密度 | 2025招聘 | AI招聘占比 | 象限"]
      .concat(top.map((r) => `${r["股票简称"]} | ${Number(r["AI核心词密度_每万字"]).toFixed(1)} | ${r["招聘记录数_去重后"]} | ${(Number(r["AI招聘占比"])*100).toFixed(1)}% | ${r["布局象限"]}`))
      .join("\n");
    setToken(t, "title", "公司比较：技术表达与人才动作并不总同步");
    setToken(t, "body1.topic", "四象限代理比较");
    setToken(t, "body1.loremIpsumDolorSitAmetConsecteturAdipiscing", "9家技术领先型、9家稳健应用型、6家技术聚焦型、6家招聘扩张型。缺少统一财务表，因此不做盈利能力因果推断。");
    setToken(t, "body2", table);
    setToken(t, "footer1", "06");
    const slide = buildSlide14(presentation, t);
    const tableValues = [
      ["公司", "AI密度", "2025招聘", "AI招聘占比", "象限"],
      ...top.map((r) => [
        r["股票简称"],
        Number(r["AI核心词密度_每万字"]).toFixed(1),
        r["招聘记录数_去重后"],
        `${(Number(r["AI招聘占比"]) * 100).toFixed(1)}%`,
        r["布局象限"],
      ]),
    ];
    const tableObject = slide.tables.items[0];
    for (let row = 0; row < tableValues.length; row += 1) {
      for (let col = 0; col < tableValues[row].length; col += 1) {
        const cell = tableObject.getCell(row, col);
        cell.value = tableValues[row][col];
        cell.text.style = { typeface: FONT, fontSize: row === 0 ? 15 : 14, bold: row === 0, color: row === 0 ? "#FFFFFF" : INK };
        if (row === 0) cell.fill = NAVY;
      }
    }
    addNotes(slide, "3:55—4:45", [
      "四象限由年报AI核心词密度和AI招聘占比的样本中位数切分。",
      "重点看一致性：高表达高招聘可能是技术领先型；高表达低招聘可能依赖既有团队或外部合作；但不能把代理变量当作财务绩效。",
    ], ["results/company_semantic_summary.csv", "results/analysis_summary.json"]);
  }

  // 7 Recruitment mix — editable chart
  {
    const cats = summary.recruitment.job_categories.slice(0, 7);
    const slide = addManualSlide(presentation, "招聘需求：工程基本盘之上，AI岗位形成独立梯队", "2025 TALENT DEMAND", 7);
    slide.charts.add("bar", {
      position: { left: 50, top: 160, width: 830, height: 470 },
      categories: cats.map((x) => x["岗位类别"]),
      series: [
        { name: "岗位占比", values: cats.map((x) => x["占比"] * 100), fill: BLUE },
        { name: "类别内AI相关占比", values: cats.map((x) => x["AI相关占比"] * 100), fill: ORANGE },
      ],
      hasLegend: true, legend: { position: "bottom", overlay: false },
      barOptions: { direction: "bar", grouping: "clustered", gapWidth: 55 },
      dataLabels: { showValue: true, position: "outEnd" },
      xAxis: chartAxis(100, 20),
      yAxis: { visible: true, deleted: false, textStyle: { typeface: FONT, fontSize: "12px", color: INK } },
      chartFill: "#FFFFFF", chartLine: { style: "solid", width: 0, fill: "#FFFFFF" }, plotAreaFill: { type: "none" },
    });
    addCallout(slide, "7,402条\n2025年去重岗位", { left: 920, top: 178, width: 260, height: 112 });
    addCallout(slide, "13.59%\n核心AI岗位占比", { left: 920, top: 316, width: 260, height: 112 }, "#FFF7E6");
    addText(slide, "AI/算法中位月薪\n13k—19k/月", { left: 940, top: 478, width: 220, height: 78 }, { fontSize: 22, bold: true, color: NAVY });
    addNotes(slide, "4:45—5:50", [
      "数据工程/分析占27.78%，软件开发占24.33%，AI/算法占14.69%。",
      "AI/算法类别内部有87.76%命中核心AI技术栈，薪资中位区间13k到19k。",
      "沟通、团队、Java、SQL、银行业务和责任心仍是全样本高频能力。",
    ], ["results/recruitment_summary.json", "results/top_skills.csv"]);
  }

  // 8 Prompt design — Codex Grid slide 06
  {
    const t = clone(slide06Tokens); applyFont(t);
    setToken(t, "title", "Prompt不是一句话：它是一份可执行的数据契约");
    setToken(t, "body1.titleHere", "v1.0 自由指令");
    setToken(t, "body1.loremIpsumDolorSitAmetConsecteturAdipiscing", "一句话要求抽取字段。优点是短；问题是格式漂移、常识补写、难以批量校验。");
    setToken(t, "body2.titleHere", "v2.0 Schema约束");
    setToken(t, "body2.loremIpsumDolorSitAmetConsecteturAdipiscing", "固定JSON字段、缺失返回null、薪资统一元/月、禁止从常识推断原文没有的信息。");
    setToken(t, "body3.titleHere", "v3.0 少样本+自检");
    setToken(t, "body3.loremIpsumDolorSitAmetConsecteturAdipiscing", "加入正反例、证据字段、AI技术栈边界和输出前自检；目标是稳定而非更“会说”。");
    setToken(t, "footer1", "08");
    const slide = buildSlide06(presentation, t);
    addNotes(slide, "5:50—6:50", [
      "三版Prompt解决的不是语言优美，而是字段是否可落库、缺失是否诚实、输出是否可验证。",
      "v3.0明确区分Java、数据库等通用工程技术与大模型、机器学习等核心AI技术，避免AI岗位过度识别。",
    ], ["Prompt设计文档.md", "prompts/v1_minimal.txt", "prompts/v2_schema_json.txt", "prompts/v3_fewshot_validate.txt"]);
  }

  // 9 Prompt evaluation — editable chart
  {
    const slide = addManualSlide(presentation, "结构化约束让输出从“能读”走向“能验”", "PROMPT EVALUATION", 9);
    const versions = prompt.map((r) => r["Prompt版本"]);
    slide.charts.add("bar", {
      position: { left: 55, top: 175, width: 790, height: 425 },
      categories: versions,
      series: [
        { name: "核心字段准确率", values: prompt.map((r) => Number(r["核心字段准确率"]) * 100), fill: BLUE },
        { name: "JSON有效率", values: prompt.map((r) => Number(r["JSON有效率"]) * 100), fill: GREEN },
        { name: "技能F1", values: prompt.map((r) => Number(r["技能F1"]) * 100), fill: ORANGE },
      ],
      hasLegend: true, legend: { position: "bottom", overlay: false },
      barOptions: { direction: "column", grouping: "clustered", gapWidth: 70 },
      dataLabels: { showValue: true, position: "outEnd" },
      xAxis: { visible: true, deleted: false, textStyle: { typeface: FONT, fontSize: "13px", color: INK } },
      yAxis: chartAxis(100, 20), chartFill: "#FFFFFF", chartLine: { style: "solid", width: 0, fill: "#FFFFFF" }, plotAreaFill: { type: "none" },
    });
    addCallout(slide, "v1.0\n字段准确率 12.5%\nJSON有效率 0%", { left: 895, top: 184, width: 290, height: 132 }, "#FFF2F2");
    addCallout(slide, "v3.0\n字段准确率 100%\n技能F1 100%", { left: 895, top: 344, width: 290, height: 132 }, "#E9F8F0");
    addText(slide, "36条分层样本｜轻微文本扰动稳定率100%", { left: 905, top: 514, width: 270, height: 58 }, { fontSize: 17, color: NAVY, bold: true });
    addText(slide, "离线提示契约验证，不是在线LLM性能基准", { left: 895, top: 594, width: 290, height: 42 }, { fontSize: 14, color: RED, bold: true });
    addNotes(slide, "6:50—7:45", [
      "用36条分层样本做离线契约验证。v1.0自由文本因此JSON有效率为0，v2.0和v3.0达到100%。",
      "必须说明这不是在线大模型基准；若有API密钥，应补充多温度、多轮采样和人工盲评。",
    ], ["results/prompt_metrics.csv", "results/prompt_eval_records.jsonl"]);
  }

  // 10 Replacement risk — editable chart
  {
    const ordered = [...risk].sort((a, b) => Number(b["AI替代风险分"]) - Number(a["AI替代风险分"]));
    const slide = addManualSlide(presentation, "AI先替代的是任务，不是完整岗位", "TASK EXPOSURE", 10);
    slide.charts.add("bar", {
      position: { left: 55, top: 160, width: 800, height: 480 },
      categories: ordered.map((r) => r["岗位类别"]),
      series: [{ name: "AI替代风险分", values: ordered.map((r) => Number(r["AI替代风险分"])), fill: ORANGE }],
      hasLegend: false, barOptions: { direction: "bar", grouping: "clustered", gapWidth: 38 },
      dataLabels: { showValue: true, position: "outEnd" },
      xAxis: chartAxis(100, 20),
      yAxis: { visible: true, deleted: false, textStyle: { typeface: FONT, fontSize: "12px", color: INK } },
      chartFill: "#FFFFFF", chartLine: { style: "solid", width: 0, fill: "#FFFFFF" }, plotAreaFill: { type: "none" },
    });
    addCallout(slide, "最高：测试/质量 65.2", { left: 900, top: 190, width: 285, height: 78 }, "#FFF2F2");
    addCallout(slide, "最低：产品/项目 26.4", { left: 900, top: 292, width: 285, height: 78 }, "#E9F8F0");
    addText(slide, "量表维度", { left: 910, top: 406, width: 250, height: 30 }, { fontSize: 19, bold: true, color: NAVY });
    addText(slide, "常规性｜结构化程度\n复杂判断｜人际互动｜合规责任", { left: 910, top: 444, width: 250, height: 92 }, { fontSize: 17, color: INK });
    addText(slide, "规则比较模型，不作为裁员或个人决策的唯一依据", { left: 900, top: 570, width: 285, height: 52 }, { fontSize: 14, bold: true, color: RED });
    addNotes(slide, "7:45—8:35", [
      "风险分由常规性、结构化程度、复杂判断、人际互动和合规责任五维组成。",
      "测试/质量最高，产品/项目最低。含义是任务可自动化暴露度，而非岗位会整体消失。",
    ], ["results/job_replacement_risk.csv", "src/analysis_pipeline.py中的五维评分公式"]);
  }

  // 11 Human-AI workflow — Codex Grid slide 18
  {
    const t = clone(slide18Tokens); applyFont(t);
    setToken(t, "title", "风控专员：让机器处理规模，让人类承担边界与责任");
    setToken(t, "label1", "阶段1"); setToken(t, "label2", "阶段2"); setToken(t, "label3", "阶段3");
    setToken(t, "body1.titleHere", "接入与初筛");
    setToken(t, "body1.loremIpsumDolorSitAmetConsecteturAdipiscing", "AI抽取信息、检查格式、检测异常；人类确认授权范围、阈值与数据偏差。");
    setToken(t, "body2.titleHere", "分析与决策");
    setToken(t, "body2.loremIpsumDolorSitAmetConsecteturAdipiscing", "AI给出证据链、反例和不确定性；人类核实事实，对高风险与例外案件最终裁决。");
    setToken(t, "body3.titleHere", "复核与反馈");
    setToken(t, "body3.loremIpsumDolorSitAmetConsecteturAdipiscing", "AI监测漂移与误报；人类处理申诉、审批规则变更，并确保可回滚、可审计。");
    setToken(t, "footer1", "11");
    const slide = buildSlide18(presentation, t);
    addNotes(slide, "8:35—9:25", [
      "协同不是机器先做、人类盖章。高风险决定必须保留人工复核、真实否决权和申诉通道。",
      "AI要提供证据、不确定性和反例；人类负责目标、边界、例外与责任签署。",
    ], ["分析报告第16章：风控专员的人机协同流程"]);
  }

  // 12 Close — Codex Grid slide 26
  {
    const t = clone(slide26Tokens); applyFont(t);
    setToken(t, "title", "SYNTHESIS");
    setToken(t, "title2", "技术表达 × 人才动作 × 可审计协同");
    setToken(t, "title3.loremIpsumDetails", "公司：用证据对齐AI叙事与真实人才投入");
    setToken(t, "title3.loremIpsumDetails2", "学生：金融场景 + 数据工程 + AI评估形成T型能力");
    setToken(t, "title3.loremIpsumDetails3", "提交前：替换学号姓名，并按“学号+姓名”重命名压缩包");
    const slide = buildSlide26(presentation, t);
    addNotes(slide, "9:25—10:00", [
      "收束为三句话：AI词频不是财务绩效；AI替代的是任务组合；稳定的大模型应用依赖可执行的数据契约。",
      "最后给出行动：企业补齐财务、官网产品和真实模型评测；学生把工程、金融和责任能力叠加起来。",
    ], ["results/analysis_summary.json", "分析报告.pdf"]);
  }

  await fs.mkdir(path.dirname(outputPath), { recursive: true });
  await fs.mkdir(QA_DIR, { recursive: true });
  for (const [index, slide] of presentation.slides.items.entries()) {
    const stem = `slide-${String(index + 1).padStart(2, "0")}`;
    const png = await presentation.export({ slide, format: "png", scale: 1 });
    await writeBlob(path.join(QA_DIR, `${stem}.png`), png);
    const layout = await slide.export({ format: "layout" });
    await fs.writeFile(path.join(QA_DIR, `${stem}.layout.json`), await layout.text());
  }
  const montage = await presentation.export({ format: "webp", montage: true, scale: 1 });
  await writeBlob(path.join(QA_DIR, "deck-montage.webp"), montage);
  const pptx = await PresentationFile.exportPptx(presentation);
  await pptx.save(outputPath);
  console.log(outputPath);
}

const outputArg = process.argv[2] ? path.resolve(process.argv[2]) : DEFAULT_OUTPUT;
buildDeck(outputArg).catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
