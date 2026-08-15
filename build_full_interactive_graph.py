"""Build a standalone, offline interactive graph for all 30 companies.

The generated HTML has no CDN dependency. It consumes the full graph CSVs
created by ``analysis_pipeline.py`` and keeps company-level evidence from
``company_semantic_summary.csv`` in the detail panel.
"""

from __future__ import annotations

import csv
import json
import math
import re
from collections import defaultdict
from datetime import date
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
RESULTS = REPO / "results"
FIGURES = REPO / "figures"
TOP_LEVEL_OUTPUT = REPO.parent / "知识图谱_30家公司_全量交互版.html"
REPO_OUTPUT = FIGURES / "knowledge_graph_full_interactive.html"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def company_name(label: str) -> str:
    return re.sub(r"\(\d{6}\)$", "", label).strip()


def build_graph_data() -> dict:
    raw_nodes = read_csv(RESULTS / "knowledge_graph_nodes.csv")
    raw_edges = read_csv(RESULTS / "knowledge_graph_edges.csv")
    companies = read_csv(RESULTS / "company_semantic_summary.csv")
    company_meta = {f"company:{row['股票代码'].zfill(6)}": row for row in companies}

    # Aggregate repeated category-keyword links across companies. Company to
    # category links are already unique, but the same aggregation is harmless.
    aggregated: dict[tuple[str, str, str], float] = defaultdict(float)
    for edge in raw_edges:
        key = (edge["source"], edge["target"], edge["relation"])
        aggregated[key] += float(edge.get("weight") or 0)

    weighted_degree: dict[str, float] = defaultdict(float)
    degree: dict[str, int] = defaultdict(int)
    for (source, target, _), weight in aggregated.items():
        weighted_degree[source] += weight
        weighted_degree[target] += weight
        degree[source] += 1
        degree[target] += 1

    nodes = []
    group_map = {"company": "company", "category": "technology", "keyword": "keyword"}
    for raw in raw_nodes:
        node_id = raw["node_id"]
        group = group_map[raw["node_type"]]
        label = raw["label"]
        entry = {
            "id": node_id,
            "label": label,
            "shortLabel": company_name(label) if group == "company" else label,
            "group": group,
            "degree": degree[node_id],
            "weightedDegree": round(weighted_degree[node_id], 2),
        }
        if group == "company":
            meta = company_meta.get(node_id, {})
            entry.update({
                "code": (meta.get("股票代码") or node_id.split(":")[-1]).zfill(6),
                "company": meta.get("股票简称") or company_name(label),
                "coreAiDensity": float(meta.get("AI核心词密度_每万字") or 0),
                "recruitment": int(float(meta.get("招聘记录数_去重后") or 0)),
                "aiRecruitmentShare": float(meta.get("AI招聘占比") or 0),
                "mainDirection": meta.get("主技术方向") or "未识别",
                "quadrant": meta.get("布局象限") or "未分类",
                "city": meta.get("主要招聘城市") or "未知",
                "employment": meta.get("主要雇佣关系") or "未知",
            })
            entry["size"] = round(13 + min(10, math.log1p(entry["weightedDegree"]) * 1.35), 2)
        elif group == "technology":
            entry["size"] = round(23 + min(11, math.log1p(entry["weightedDegree"])), 2)
        else:
            entry["size"] = round(7 + min(7, math.log1p(entry["weightedDegree"]) * 0.75), 2)
        nodes.append(entry)

    links = [
        {
            "source": source,
            "target": target,
            "relation": relation,
            "weight": round(weight, 2),
        }
        for (source, target, relation), weight in aggregated.items()
    ]

    group_counts = defaultdict(int)
    for node in nodes:
        group_counts[node["group"]] += 1
    return {
        "nodes": nodes,
        "links": links,
        "meta": {
            "companies": group_counts["company"],
            "technologies": group_counts["technology"],
            "keywords": group_counts["keyword"],
            "rawEdges": len(raw_edges),
            "uniqueEdges": len(links),
            "generated": str(date.today()),
            "scope": "30家公司2025年年度MD&A；公司—技术方向—关键词全量关系",
        },
    }


HTML_TEMPLATE = r'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>30家公司AI金融科技全量知识图谱</title>
  <style>
    :root{
      --bg:#08111f;--panel:rgba(15,29,49,.91);--panel2:rgba(25,43,68,.86);
      --line:rgba(166,190,220,.22);--text:#edf4ff;--muted:#9db0c7;
      --blue:#4389ff;--green:#39d98a;--orange:#ffb243;--accent:#8d79ff;
    }
    *{box-sizing:border-box} html,body{width:100%;height:100%;margin:0;overflow:hidden}
    body{font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif;background:
      radial-gradient(circle at 16% 18%,rgba(48,102,178,.22),transparent 35%),
      radial-gradient(circle at 84% 84%,rgba(109,72,178,.16),transparent 34%),var(--bg);color:var(--text)}
    button,input,select{font:inherit}.topbar{position:fixed;z-index:20;left:18px;right:18px;top:16px;
      min-height:66px;padding:10px 14px;border:1px solid rgba(255,255,255,.1);border-radius:18px;
      background:var(--panel);backdrop-filter:blur(16px);box-shadow:0 16px 50px rgba(0,0,0,.32);
      display:flex;align-items:center;gap:12px;flex-wrap:wrap}
    .brand{display:flex;align-items:center;gap:10px;margin-right:4px}.brand-mark{width:38px;height:38px;
      display:grid;place-items:center;border-radius:12px;background:linear-gradient(135deg,var(--blue),var(--accent));
      box-shadow:0 7px 22px rgba(67,137,255,.35);font-size:20px}.brand h1{font-size:17px;line-height:1.2;margin:0}
    .brand small{display:block;color:var(--muted);font-size:10px;margin-top:3px}.legend{display:flex;gap:9px;align-items:center}
    .legend button,.tool{border:1px solid rgba(255,255,255,.1);color:var(--text);background:rgba(255,255,255,.05);
      border-radius:10px;padding:7px 10px;cursor:pointer;transition:.18s}.legend button:hover,.tool:hover{background:rgba(255,255,255,.11)}
    .legend button.off{opacity:.36}.dot{width:9px;height:9px;border-radius:50%;display:inline-block;margin-right:5px}
    .search{display:flex;gap:6px;flex:1;min-width:240px;max-width:420px}.search input,.select{width:100%;border:1px solid rgba(255,255,255,.12);
      color:var(--text);background:rgba(255,255,255,.055);outline:0;border-radius:10px;padding:8px 10px}
    .search input:focus,.select:focus{border-color:var(--blue);box-shadow:0 0 0 3px rgba(67,137,255,.14)}
    option{background:#12243c}.stats{margin-left:auto;color:var(--muted);font-size:11px;white-space:nowrap}
    #stage{position:absolute;inset:0}svg{display:block;width:100%;height:100%;touch-action:none;user-select:none}
    .link{stroke:var(--line);stroke-linecap:round;transition:opacity .18s,stroke .18s}.link.layout{stroke:rgba(87,150,255,.25)}
    .link.contains{stroke:rgba(88,225,166,.19)}.node{cursor:pointer}.node circle{transition:opacity .2s,stroke-width .2s,filter .2s}
    .node:hover circle{filter:brightness(1.2) drop-shadow(0 0 8px currentColor)}.node text{fill:#eaf2ff;text-anchor:middle;
      dominant-baseline:hanging;pointer-events:none;paint-order:stroke;stroke:#08111f;stroke-width:3px;stroke-linejoin:round}
    .node.company text{font-size:11px;font-weight:700}.node.technology text{font-size:11px;font-weight:700}.node.keyword text{font-size:9px;fill:#c9d8ea}
    .node.dim,.link.dim{opacity:.07}.node.neighbor circle{stroke:#fff;stroke-width:2.5px}.node.selected circle{stroke:#ffe071;stroke-width:4px;filter:drop-shadow(0 0 10px #ffcf43)}
    .side{position:fixed;z-index:18;right:18px;top:98px;width:318px;max-height:calc(100vh - 118px);overflow:auto;
      padding:16px;border:1px solid rgba(255,255,255,.1);border-radius:16px;background:var(--panel);backdrop-filter:blur(16px);
      box-shadow:0 16px 50px rgba(0,0,0,.3);transform:translateX(350px);transition:transform .24s}.side.open{transform:none}
    .side h2{font-size:20px;margin:0 30px 5px 0}.side .type{font-size:12px;color:var(--muted);margin-bottom:15px}.close{position:absolute;right:12px;top:12px}
    .metric-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:10px 0}.metric{background:rgba(255,255,255,.055);border:1px solid rgba(255,255,255,.08);
      padding:10px;border-radius:10px}.metric b{font-size:16px;display:block}.metric span{font-size:10px;color:var(--muted)}
    .section-title{margin:15px 0 8px;font-size:12px;color:#7fb2ff}.relations{display:flex;flex-wrap:wrap;gap:6px}.pill{border-radius:999px;padding:5px 8px;
      background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.08);font-size:11px;color:#dbe8f8;cursor:pointer}
    .bottom{position:fixed;z-index:15;left:18px;bottom:16px;display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:9px 12px;
      border:1px solid rgba(255,255,255,.1);border-radius:13px;background:var(--panel);backdrop-filter:blur(14px)}
    .bottom label{font-size:11px;color:var(--muted)}input[type=range]{accent-color:var(--blue);width:110px}.hint{font-size:10px;color:var(--muted)}
    .tooltip{position:fixed;z-index:50;pointer-events:none;display:none;max-width:280px;padding:9px 11px;border-radius:10px;
      background:rgba(5,13,25,.95);border:1px solid rgba(255,255,255,.12);box-shadow:0 10px 30px rgba(0,0,0,.4);font-size:12px}
    .tooltip b{color:#8ebaff}.empty{font-size:12px;color:var(--muted)}
    @media(max-width:900px){.brand small,.stats,.hint{display:none}.topbar{left:8px;right:8px;top:8px}.side{right:8px;top:154px;width:min(320px,calc(100vw - 16px));max-height:calc(100vh - 170px)}
      .bottom{left:8px;right:8px;bottom:8px}.search{order:4;max-width:none;min-width:100%}.legend{margin-left:auto}}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="brand"><div class="brand-mark">◎</div><div><h1>AI金融科技全量知识图谱</h1><small>30家公司 · 公司—技术方向—关键词</small></div></div>
    <div class="legend" aria-label="节点类型筛选">
      <button data-group="company"><span class="dot" style="background:var(--blue)"></span>公司 <b id="companyCount"></b></button>
      <button data-group="technology"><span class="dot" style="background:var(--orange)"></span>技术方向 <b id="technologyCount"></b></button>
      <button data-group="keyword"><span class="dot" style="background:var(--green)"></span>关键词 <b id="keywordCount"></b></button>
    </div>
    <div class="search"><input id="searchInput" aria-label="搜索公司、技术方向或关键词" placeholder="搜索公司、代码、方向或关键词…"/><button class="tool" id="searchBtn">定位</button></div>
    <select class="select" id="companySelect" aria-label="选择公司" style="max-width:160px"><option value="">选择公司…</option></select>
    <div class="stats" id="stats"></div>
  </header>
  <main id="stage"><svg id="graph" role="img" aria-label="30家公司AI金融科技全量知识图谱"><g id="viewport"><g id="links"></g><g id="nodes"></g></g></svg></main>
  <aside class="side" id="side"><button class="tool close" id="closeSide" aria-label="关闭详情">×</button><div id="detail"></div></aside>
  <div class="bottom">
    <button class="tool" id="resetBtn">重置视图</button><button class="tool" id="clearBtn">清除聚焦</button><button class="tool" id="pauseBtn">暂停布局</button>
    <button class="tool" id="labelsBtn">隐藏关键词标签</button><button class="tool" id="exportBtn">导出PNG</button>
    <label>最小边权 <b id="thresholdValue">0</b></label><input id="threshold" type="range" min="0" max="100" step="1" value="0"/>
    <span class="hint">滚轮缩放 · 拖动画布 · 拖拽节点固定 · 单击查看关系</span>
  </div>
  <div class="tooltip" id="tooltip"></div>
  <script>
  const graphData = __GRAPH_DATA__;
  const COLORS={company:'#4389ff',technology:'#ffb243',keyword:'#39d98a'};
  const TYPE={company:'公司',technology:'技术方向',keyword:'关键词'};
  const svg=document.getElementById('graph'), viewport=document.getElementById('viewport');
  const linksLayer=document.getElementById('links'), nodesLayer=document.getElementById('nodes');
  const tooltip=document.getElementById('tooltip'), side=document.getElementById('side'), detail=document.getElementById('detail');
  const state={transform:{x:0,y:0,k:1},dragNode:null,panning:false,start:null,paused:false,labels:true,focus:null,
    visible:{company:true,technology:true,keyword:true},threshold:0,alpha:1};
  const nodes=graphData.nodes.map(d=>({...d,x:0,y:0,vx:0,vy:0,fixed:false}));
  const byId=new Map(nodes.map(d=>[d.id,d]));
  const links=graphData.links.map(d=>({...d,source:byId.get(d.source),target:byId.get(d.target)}));
  const neighbors=new Map(nodes.map(n=>[n.id,new Set()])); links.forEach(l=>{neighbors.get(l.source.id).add(l.target.id);neighbors.get(l.target.id).add(l.source.id)});
  const maxWeight=Math.max(...links.map(l=>l.weight));
  const quantile=v=>Math.round((Math.log1p(v)/Math.log1p(maxWeight))*100);

  function setInitial(){
    const w=window.innerWidth,h=window.innerHeight, top=115,bottom=85, usable=Math.max(300,h-top-bottom);
    const companies=nodes.filter(n=>n.group==='company').sort((a,b)=>a.code.localeCompare(b.code));
    const tech=nodes.filter(n=>n.group==='technology').sort((a,b)=>b.weightedDegree-a.weightedDegree);
    const keywords=nodes.filter(n=>n.group==='keyword').sort((a,b)=>b.weightedDegree-a.weightedDegree);
    companies.forEach((n,i)=>{const col=i%2,row=Math.floor(i/2);n.x=w*.13+col*115+(Math.random()-.5)*18;n.y=top+(row+.5)*usable/Math.ceil(companies.length/2);n.vx=n.vy=0;n.fixed=false});
    tech.forEach((n,i)=>{n.x=w*.49+(Math.random()-.5)*35;n.y=top+(i+.5)*usable/tech.length;n.vx=n.vy=0;n.fixed=false});
    const techIndex=new Map(tech.map((n,i)=>[n.id,i]));
    keywords.forEach((n,i)=>{const parent=links.find(l=>l.target.id===n.id)?.source;const idx=techIndex.get(parent?.id)??(i%tech.length);
      n.x=w*.80+(i%3)*82+(Math.random()-.5)*20;n.y=top+(idx+.5)*usable/tech.length+((i%7)-3)*16;n.vx=n.vy=0;n.fixed=false});
    state.alpha=1;
  }

  function lineWidth(weight){return .5+Math.min(4,Math.log1p(weight)*.55)}
  function create(){
    linksLayer.innerHTML='';nodesLayer.innerHTML='';
    links.forEach((l,i)=>{const el=document.createElementNS('http://www.w3.org/2000/svg','line');el.classList.add('link',l.relation==='布局'?'layout':'contains');
      el.dataset.index=i;el.setAttribute('stroke-width',lineWidth(l.weight));linksLayer.appendChild(el);l.el=el});
    nodes.forEach((n,i)=>{const g=document.createElementNS('http://www.w3.org/2000/svg','g');g.classList.add('node',n.group);g.dataset.index=i;g.setAttribute('tabindex','0');
      const c=document.createElementNS('http://www.w3.org/2000/svg','circle');c.setAttribute('r',n.size);c.setAttribute('fill',COLORS[n.group]);c.setAttribute('stroke','#08111f');c.setAttribute('stroke-width','2');
      const t=document.createElementNS('http://www.w3.org/2000/svg','text');t.setAttribute('y',n.size+7);t.textContent=n.shortLabel;g.append(c,t);nodesLayer.appendChild(g);n.el=g;
      g.addEventListener('pointerdown',e=>startNodeDrag(e,n));g.addEventListener('click',e=>{e.stopPropagation();selectNode(n)});g.addEventListener('keydown',e=>{if(e.key==='Enter')selectNode(n)});
      g.addEventListener('mouseenter',e=>showTip(e,n));g.addEventListener('mousemove',moveTip);g.addEventListener('mouseleave',()=>tooltip.style.display='none');
      g.addEventListener('dblclick',e=>{e.preventDefault();n.fixed=!n.fixed;state.alpha=.45;render()});
    });
  }

  function simulate(){
    if(!state.paused && state.alpha>.003){
      const a=state.alpha;
      links.forEach(l=>{const dx=l.target.x-l.source.x,dy=l.target.y-l.source.y,dist=Math.hypot(dx,dy)||1;const desired=l.relation==='布局'?175:105;
        const f=(dist-desired)*.0018*a,fx=dx/dist*f,fy=dy/dist*f;if(!l.source.fixed){l.source.vx+=fx;l.source.vy+=fy}if(!l.target.fixed){l.target.vx-=fx;l.target.vy-=fy}});
      for(let i=0;i<nodes.length;i++)for(let j=i+1;j<nodes.length;j++){const p=nodes[i],q=nodes[j];let dx=q.x-p.x,dy=q.y-p.y,d2=dx*dx+dy*dy;if(d2<1){dx=.1;dy=.1;d2=.02}
        const min=p.size+q.size+18,dist=Math.sqrt(d2);if(dist<250){const repel=(p.group===q.group?1250:650)*a/d2,fx=dx/dist*repel,fy=dy/dist*repel;if(!p.fixed){p.vx-=fx;p.vy-=fy}if(!q.fixed){q.vx+=fx;q.vy+=fy}}
        if(dist<min){const push=(min-dist)*.025*a,fx=dx/dist*push,fy=dy/dist*push;if(!p.fixed){p.vx-=fx;p.vy-=fy}if(!q.fixed){q.vx+=fx;q.vy+=fy}}}
      const w=innerWidth,h=innerHeight,anchors={company:w*.18,technology:w*.50,keyword:w*.82};
      nodes.forEach(n=>{if(n.fixed)return;n.vx+=(anchors[n.group]-n.x)*.0007*a;n.vy+=(h*.53-n.y)*.00008*a;n.vx*=.88;n.vy*=.88;n.x+=n.vx;n.y+=n.vy});
      state.alpha*=.987;
    }
    render();requestAnimationFrame(simulate);
  }

  function render(){
    const minQ=state.threshold;
    links.forEach(l=>{l.el.setAttribute('x1',l.source.x);l.el.setAttribute('y1',l.source.y);l.el.setAttribute('x2',l.target.x);l.el.setAttribute('y2',l.target.y);
      const visible=state.visible[l.source.group]&&state.visible[l.target.group]&&quantile(l.weight)>=minQ;l.el.style.display=visible?'':'none'});
    nodes.forEach(n=>{n.el.setAttribute('transform',`translate(${n.x},${n.y})`);n.el.style.display=state.visible[n.group]?'':'none';
      const label=n.el.querySelector('text');label.style.display=(n.group!=='keyword'||state.labels||state.focus===n.id)?'':'none';n.el.querySelector('circle').setAttribute('stroke',n.fixed?'#e7c7ff':'#08111f')});
    if(state.focus)applyFocus();
  }

  function applyFocus(){
    const set=neighbors.get(state.focus)||new Set();nodes.forEach(n=>{n.el.classList.toggle('selected',n.id===state.focus);n.el.classList.toggle('neighbor',set.has(n.id));n.el.classList.toggle('dim',n.id!==state.focus&&!set.has(n.id))});
    links.forEach(l=>l.el.classList.toggle('dim',l.source.id!==state.focus&&l.target.id!==state.focus));
  }
  function clearFocus(){state.focus=null;nodes.forEach(n=>n.el.classList.remove('selected','neighbor','dim'));links.forEach(l=>l.el.classList.remove('dim'));side.classList.remove('open')}
  function selectNode(n){state.focus=n.id;applyFocus();showDetail(n);side.classList.add('open')}
  function connected(n){return links.filter(l=>l.source.id===n.id||l.target.id===n.id).sort((a,b)=>b.weight-a.weight)}
  function showDetail(n){const rel=connected(n);let metrics='';if(n.group==='company')metrics=`<div class="metric-grid">
      <div class="metric"><b>${n.coreAiDensity.toFixed(1)}</b><span>核心AI词/万字</span></div><div class="metric"><b>${n.recruitment}</b><span>2025招聘记录</span></div>
      <div class="metric"><b>${(n.aiRecruitmentShare*100).toFixed(1)}%</b><span>AI招聘占比</span></div><div class="metric"><b>${n.quadrant}</b><span>布局象限</span></div></div>
      <div class="section-title">公司证据</div><div class="empty">主技术方向：${n.mainDirection}<br>主要城市：${n.city}<br>雇佣关系：${n.employment}</div>`;
    detail.innerHTML=`<h2>${n.shortLabel}</h2><div class="type">${TYPE[n.group]}${n.code?' · '+n.code:''} · 关联 ${rel.length} 个节点</div>${metrics}
      <div class="section-title">直接关联</div><div class="relations">${rel.map(l=>{const other=l.source.id===n.id?l.target:l.source;return `<button class="pill" data-id="${other.id}">${other.shortLabel} · ${Math.round(l.weight)}</button>`}).join('')||'<span class="empty">暂无关系</span>'}</div>`;
    detail.querySelectorAll('[data-id]').forEach(el=>el.onclick=()=>selectNode(byId.get(el.dataset.id)))}
  function showTip(e,n){tooltip.style.display='block';tooltip.innerHTML=`<b>${n.shortLabel}</b><br>${TYPE[n.group]} · ${n.degree}条直接关系${n.code?'<br>股票代码 '+n.code:''}`;moveTip(e)}
  function moveTip(e){tooltip.style.left=Math.min(innerWidth-300,e.clientX+14)+'px';tooltip.style.top=Math.min(innerHeight-100,e.clientY+14)+'px'}

  function graphPoint(e){const r=svg.getBoundingClientRect();return{x:(e.clientX-r.left-state.transform.x)/state.transform.k,y:(e.clientY-r.top-state.transform.y)/state.transform.k}}
  function startNodeDrag(e,n){e.stopPropagation();state.dragNode=n;n.fixed=true;const p=graphPoint(e);n.x=p.x;n.y=p.y;n.el.setPointerCapture(e.pointerId);state.alpha=.45}
  svg.addEventListener('pointermove',e=>{if(state.dragNode){const p=graphPoint(e);state.dragNode.x=p.x;state.dragNode.y=p.y;state.alpha=.35;return}if(state.panning){state.transform.x=e.clientX-state.start.x;state.transform.y=e.clientY-state.start.y;applyTransform()}});
  svg.addEventListener('pointerup',()=>{state.dragNode=null;state.panning=false});svg.addEventListener('pointercancel',()=>{state.dragNode=null;state.panning=false});
  svg.addEventListener('pointerdown',e=>{if(e.target.closest('.node'))return;clearFocus();state.panning=true;state.start={x:e.clientX-state.transform.x,y:e.clientY-state.transform.y}});
  svg.addEventListener('wheel',e=>{e.preventDefault();const old=state.transform.k,factor=e.deltaY<0?1.12:.89,next=Math.max(.25,Math.min(4,old*factor));
    const r=svg.getBoundingClientRect(),px=e.clientX-r.left,py=e.clientY-r.top;state.transform.x=px-(px-state.transform.x)*next/old;state.transform.y=py-(py-state.transform.y)*next/old;state.transform.k=next;applyTransform()},{passive:false});
  function applyTransform(){viewport.setAttribute('transform',`translate(${state.transform.x},${state.transform.y}) scale(${state.transform.k})`)}
  function zoomTo(n){state.transform.k=1.35;state.transform.x=innerWidth/2-n.x*state.transform.k;state.transform.y=innerHeight/2-n.y*state.transform.k;applyTransform();selectNode(n)}
  function search(){const q=document.getElementById('searchInput').value.trim().toLowerCase();if(!q)return;const n=nodes.find(n=>n.label.toLowerCase().includes(q)||n.shortLabel.toLowerCase().includes(q)||(n.code||'').includes(q));
    if(!n){document.getElementById('searchInput').value='未找到：'+q;return}zoomTo(n)}

  document.querySelectorAll('[data-group]').forEach(btn=>btn.onclick=()=>{const g=btn.dataset.group;state.visible[g]=!state.visible[g];btn.classList.toggle('off',!state.visible[g]);render()});
  document.getElementById('searchBtn').onclick=search;document.getElementById('searchInput').addEventListener('keydown',e=>{if(e.key==='Enter')search()});
  document.getElementById('companySelect').onchange=e=>{if(e.target.value)zoomTo(byId.get(e.target.value))};
  document.getElementById('resetBtn').onclick=()=>{clearFocus();setInitial();state.transform={x:0,y:0,k:1};applyTransform()};document.getElementById('clearBtn').onclick=clearFocus;
  document.getElementById('pauseBtn').onclick=e=>{state.paused=!state.paused;e.target.textContent=state.paused?'继续布局':'暂停布局';if(!state.paused)state.alpha=.35};
  document.getElementById('labelsBtn').onclick=e=>{state.labels=!state.labels;e.target.textContent=state.labels?'隐藏关键词标签':'显示关键词标签';render()};
  document.getElementById('threshold').oninput=e=>{state.threshold=+e.target.value;document.getElementById('thresholdValue').textContent=e.target.value+'%';render()};
  document.getElementById('closeSide').onclick=()=>side.classList.remove('open');
  window.addEventListener('resize',()=>{state.alpha=.3});

  document.getElementById('exportBtn').onclick=()=>{const clone=svg.cloneNode(true);clone.setAttribute('xmlns','http://www.w3.org/2000/svg');clone.setAttribute('width',innerWidth);clone.setAttribute('height',innerHeight);
    const bg=document.createElementNS('http://www.w3.org/2000/svg','rect');bg.setAttribute('width','100%');bg.setAttribute('height','100%');bg.setAttribute('fill','#08111f');clone.insertBefore(bg,clone.firstChild);
    const style=document.createElementNS('http://www.w3.org/2000/svg','style');style.textContent=document.querySelector('style').textContent;clone.insertBefore(style,clone.firstChild);
    const blob=new Blob([new XMLSerializer().serializeToString(clone)],{type:'image/svg+xml'}),url=URL.createObjectURL(blob),img=new Image();img.onload=()=>{const c=document.createElement('canvas');c.width=innerWidth*2;c.height=innerHeight*2;
      const ctx=c.getContext('2d');ctx.scale(2,2);ctx.drawImage(img,0,0);URL.revokeObjectURL(url);const a=document.createElement('a');a.download='30家公司AI金融科技全量知识图谱.png';a.href=c.toDataURL('image/png');a.click()};img.src=url};

  document.getElementById('companyCount').textContent=graphData.meta.companies;document.getElementById('technologyCount').textContent=graphData.meta.technologies;
  document.getElementById('keywordCount').textContent=graphData.meta.keywords;document.getElementById('stats').textContent=`${nodes.length}节点 · ${links.length}条去重关系`;
  const select=document.getElementById('companySelect');nodes.filter(n=>n.group==='company').sort((a,b)=>a.code.localeCompare(b.code)).forEach(n=>{const o=document.createElement('option');o.value=n.id;o.textContent=`${n.code} ${n.company}`;select.appendChild(o)});
  setInitial();create();simulate();
  </script>
</body>
</html>'''


def main() -> None:
    data = build_graph_data()
    html = HTML_TEMPLATE.replace("__GRAPH_DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    FIGURES.mkdir(parents=True, exist_ok=True)
    for path in [REPO_OUTPUT, TOP_LEVEL_OUTPUT]:
        path.write_text(html, encoding="utf-8")
        print(path)
    summary = {
        "nodes": len(data["nodes"]),
        "unique_links": len(data["links"]),
        **data["meta"],
        "output": str(TOP_LEVEL_OUTPUT),
    }
    (RESULTS / "knowledge_graph_full_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
