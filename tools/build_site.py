#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
build_site.py — 从 rules/checklist.csv 生成单文件自查页 site/selfcheck.html
无后端、无外链、断网可用。检查表升版本后重跑本脚本即可同步。
"""
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATS = {"A": "准入与备案", "B": "AI 身份告知与标识", "C": "未成年人保护",
        "D": "内容安全与情感边界", "E": "数据与隐私", "F": "产品可用性", "G": "叠加监管"}

TPL = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>拟人化互动服务合规自查（外部可观测版）</title>
<style>
:root{--ink:#16181d;--sub:#5b6270;--line:#e3e6ec;--bg:#f6f7f9;--card:#fff;
--pass:#1f7a4d;--part:#a86b00;--fail:#b3261e;--na:#6b7280;--accent:#1d4ed8}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
header{background:var(--ink);color:#fff;padding:26px 20px}
.wrap{max-width:960px;margin:0 auto;padding:0 20px}
header h1{margin:0 0 6px;font-size:22px;letter-spacing:.5px}
header p{margin:0;color:#c9ced8;font-size:13px}
.bar{position:sticky;top:0;z-index:9;background:#fff;border-bottom:1px solid var(--line);padding:10px 20px}
.bar .wrap{display:flex;gap:14px;align-items:center;flex-wrap:wrap;font-size:13px}
.score{font-size:20px;font-weight:700;color:var(--accent)}
.tier{font-weight:600;padding:2px 8px;border-radius:4px;background:#eef2ff;color:var(--accent)}
section{margin:22px 0}
h2{font-size:16px;margin:0 0 10px;padding-left:10px;border-left:3px solid var(--accent)}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 16px;margin-bottom:10px}
.q{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}
.q h3{font-size:14px;margin:0 0 4px;font-weight:600}
.id{font-family:ui-monospace,Consolas,monospace;font-size:12px;color:var(--sub);background:#f0f2f6;
padding:1px 6px;border-radius:4px;margin-right:6px}
.meta{font-size:12px;color:var(--sub);margin:2px 0 8px}
.std{font-size:13px;color:#333;background:#fafbfc;border-left:2px solid var(--line);padding:6px 10px;margin:6px 0}
.opts{display:flex;gap:6px;flex-shrink:0;flex-wrap:wrap}
.opts label{font-size:12px;border:1px solid var(--line);border-radius:18px;padding:3px 11px;cursor:pointer;
background:#fff;user-select:none;white-space:nowrap}
.opts input{display:none}
.opts input:checked+span{font-weight:700}
.opts label:has(input[value=pass]:checked){border-color:var(--pass);color:var(--pass);background:#effaf4}
.opts label:has(input[value=partial]:checked){border-color:var(--part);color:var(--part);background:#fff8e8}
.opts label:has(input[value=fail]:checked){border-color:var(--fail);color:var(--fail);background:#fdeeee}
.opts label:has(input[value=na]:checked){border-color:var(--na);color:var(--na);background:#f3f4f6}
.unobs{opacity:.62}
.tag{font-size:11px;padding:1px 6px;border-radius:3px;background:#f3f4f6;color:var(--sub);margin-left:6px}
#out{background:#fff;border:1px solid var(--line);border-radius:8px;padding:18px;margin:24px 0 40px}
#out h3{margin:0 0 10px;font-size:15px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--sub);font-weight:600}
.btn{border:1px solid var(--line);background:#fff;border-radius:6px;padding:5px 12px;font-size:13px;cursor:pointer}
.btn:hover{border-color:var(--accent);color:var(--accent)}
footer{color:var(--sub);font-size:12px;padding:20px;border-top:1px solid var(--line);background:#fff}
@media(max-width:640px){.q{flex-direction:column}.opts label{padding:4px 9px}}
</style>
</head>
<body>
<header>
  <div class="wrap">
    <h1>拟人化互动服务 · 合规自查表</h1>
    <p>依据《人工智能拟人化互动服务管理暂行办法》（2026-07-15 施行）与《人工智能生成合成内容标识办法》GB 45438-2025 · 检查表版本 __VERSION__ · 仅覆盖外部可观测项，不构成法律意见</p>
  </div>
</header>
<div class="bar"><div class="wrap">
  <span>已作答 <b id="cnt">0</b>/<span id="tot">0</span></span>
  <span>自查得分 <span class="score" id="score">—</span></span>
  <span class="tier" id="tier" style="display:none"></span>
  <button class="btn" onclick="resetAll()">清空</button>
  <button class="btn" onclick="printPage()">打印/存 PDF</button>
</div></div>

<div class="wrap" id="form"></div>
<div class="wrap"><div id="out" style="display:none"></div></div>

<footer><div class="wrap">
本页为单文件离线工具，作答仅保存在你本机浏览器（localStorage），不上传任何数据。<br>
未标注「不可观测」的项目才计分；标灰项目需内部审查或安装应用实测，不计入得分。得分 = 各已作答项得分（达标 100 / 部分 50 / 不达标 0）的等权平均。
</div></footer>

<script>
const ITEMS = __DATA__;
const CATS = __CATS__;
const KEY = "selfcheck-v1";
let state = JSON.parse(localStorage.getItem(KEY) || "{}");

function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function render(){
  const byCat = {};
  ITEMS.forEach(it => (byCat[it.cat] = byCat[it.cat] || []).push(it));
  let html = "";
  Object.keys(CATS).forEach(cat => {
    const list = byCat[cat] || [];
    if (!list.length) return;
    html += `<section><h2>${cat} · ${CATS[cat]}</h2>`;
    list.forEach(it => {
      const cls = it.obs ? "" : " unobs";
      html += `<div class="card${cls}">
        <div class="q"><div>
          <h3><span class="id">${it.id}</span>${esc(it.item)}${it.obs?"":'<span class="tag">不可观测·不计分</span>'}${it.volatile?'<span class="tag">易变项</span>':''}</h3>
          <div class="meta">${esc(it.article)} · 证据来源：${esc(it.evidence)}</div>
          <div class="std"><b>达标标准：</b>${esc(it.std)}</div>
        </div><div class="opts">${["pass","partial","fail","na"].map(v=>`
          <label><input type="radio" name="${it.id}" value="${v}" ${state[it.id]===v?"checked":""} onchange="pick('${it.id}','${v}')"><span>${{pass:"达标",partial:"部分",fail:"不达标",na:"不适用"}[v]}</span></label>`).join("")}
        </div></div>
        <div class="meta">不达标情形：${esc(it.bad)}｜整改：${esc(it.fix)}｜预估 ${it.days} 人天</div>
      </div>`;
    });
    html += "</section>";
  });
  document.getElementById("form").innerHTML = html;
  document.getElementById("tot").textContent = ITEMS.filter(i=>i.obs).length;
  compute();
}
function pick(id, v){ state[id] = v; localStorage.setItem(KEY, JSON.stringify(state)); compute(); }
function resetAll(){ if(!confirm("清空全部作答？")) return; state={}; localStorage.removeItem(KEY); render(); }
function printPage(){ window.print(); }

function compute(){
  const obs = ITEMS.filter(i=>i.obs && state[i.id] && state[i.id]!=="na");
  const answered = ITEMS.filter(i=>i.obs && state[i.id] && state[i.id]!=="na").length;
  document.getElementById("cnt").textContent = answered;
  if (!obs.length){ document.getElementById("score").textContent="—";
    document.getElementById("tier").style.display="none";
    document.getElementById("out").style.display="none"; return; }
  const val = {pass:1, partial:.5, fail:0};
  const s = obs.reduce((a,i)=>a+val[state[i.id]],0)/obs.length*100;
  const fails = obs.filter(i=>state[i.id]==="fail").length;
  let tier = fails>=3 || s<60 ? "高风险" : (fails===0 && s>=90 ? "完全达标" : "部分达标");
  document.getElementById("score").textContent = s.toFixed(1)+"%";
  const t = document.getElementById("tier"); t.style.display="inline-block"; t.textContent=tier;
  const gaps = obs.filter(i=>state[i.id]!=="pass");
  const days = gaps.reduce((a,i)=>a+(i.obs?parseFloat(i.days)||0:0),0);
  const out = document.getElementById("out");
  out.style.display="block";
  out.innerHTML = `<h3>诊断结果：${tier} · ${s.toFixed(1)}%（${obs.length} 个可观测项参与计分）</h3>
    <p style="font-size:13px;color:#5b6270">缺口 ${gaps.length} 项，预计整改 ${days.toFixed(1)} 人天。按缺口严重度（不达标优先）排序：</p>
    <table><thead><tr><th>项</th><th>检查项</th><th>判定</th><th>整改动作</th><th>人天</th></tr></thead><tbody>
    ${gaps.sort((a,b)=>(state[a.id]==="fail"?0:1)-(state[b.id]==="fail"?0:1)).map(i=>
      `<tr><td>${i.id}</td><td>${esc(i.item)}</td><td>${{partial:"部分",fail:"不达标"}[state[i.id]]}</td>
      <td>${esc(i.fix)}</td><td>${i.days}</td></tr>`).join("") ||
      "<tr><td colspan=5>全部达标，无缺口。</td></tr>"}
    </tbody></table>`;
}
render();
</script>
</body>
</html>
"""


def main():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "rules", "checklist.csv"),
                                    encoding="utf-8-sig")))
    data = [{
        "id": r["id"], "cat": r["类别"], "article": r["法条"], "item": r["检查项"],
        "evidence": r["证据来源"], "std": r["达标标准"], "bad": r["不可达标情形"],
        "fix": r["整改动作"], "days": r["人天"],
        "obs": r["外部可观测性"].startswith("可观测"),
        "volatile": r["是否易变项"] == "是",
    } for r in rows]
    html = (TPL.replace("__DATA__", json.dumps(data, ensure_ascii=False))
               .replace("__CATS__", json.dumps(CATS, ensure_ascii=False))
               .replace("__VERSION__", rows[0]["version"] if rows else ""))
    os.makedirs(os.path.join(ROOT, "site"), exist_ok=True)
    fp = os.path.join(ROOT, "site", "selfcheck.html")
    open(fp, "w", encoding="utf-8").write(html)
    print(f"[site] {fp} · {len(data)} 项 · {os.path.getsize(fp)} bytes")


if __name__ == "__main__":
    main()
