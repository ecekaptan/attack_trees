"""Build a single self-contained HTML page for one run: the evidence-graded tree with SL5 toggles."""
import json
import os

import analysis as A

HERE = os.path.dirname(os.path.abspath(__file__))


def build(d):
    def ld(n):
        p = os.path.join(d, n)
        return json.load(open(p)) if os.path.exists(p) else {}

    data = {
        "run": os.path.basename(d),
        "tree": ld("tree.json"), "evidence": ld("evidence.json"), "rand": ld("rand_map.json"),
        "tags": ld("sl5_tags.json"), "sl5": ld("sl5_analysis.json"), "scores": ld("rand_scores.json"),
        "vectors": {v["id"]: f"{v['id']} {v['name']}" for v in A.VECTORS},
        "controls": {c["id"]: c["title"] for c in A.CONTROLS},
    }
    data["scores"].pop("echo", None)
    html = TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    out = os.path.join(HERE, "results", f"viewer_{os.path.basename(d)}.html")
    open(out, "w").write(html)
    return out


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Attack tree: stealing frontier model weights</title>
<style>
:root{--bg:#fff;--panel:#f7f7f5;--line:#e7e7e7;--ink:#1a1a1a;--ink2:#5c5c5c;--ink3:#8a8a8a;
--doc:#1b64be;--pla:#519ced;--spe:#cce3fd;--accent:#257de0;--blocked:#b23b3b;--chip:#efefec}
@media (prefers-color-scheme:dark){:root{--bg:#191919;--panel:#222;--line:#303030;--ink:#efefef;--ink2:#b5b5b5;--ink3:#8c8c8c;
--doc:#6aabf1;--pla:#2370cd;--spe:#0f4a96;--accent:#338ced;--blocked:#e07474;--chip:#2b2b2b}}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--ink)}
header{padding:20px 24px 12px;border-bottom:1px solid var(--line)}
h1{font-size:19px;margin:0 0 4px;font-weight:650}.sub{color:var(--ink2);font-size:13px}
.tiles{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}
.tile{background:var(--panel);border-radius:8px;padding:8px 12px;min-width:130px}
.tile b{display:block;font-size:20px;font-weight:650}.tile span{font-size:12px;color:var(--ink2)}
.bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:10px 24px;border-bottom:1px solid var(--line);font-size:13px}
button,select{font:inherit;font-size:13px;background:var(--chip);color:var(--ink);border:1px solid var(--line);border-radius:6px;padding:4px 10px;cursor:pointer}
button.on{background:var(--accent);color:#fff;border-color:var(--accent)}
#banner{margin-left:auto;font-weight:600}
main{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(300px,1fr);min-height:70vh}
#tree{padding:12px 16px 40px;border-right:1px solid var(--line);overflow:auto}
#side{padding:16px 20px;overflow:auto}
.node{display:flex;align-items:flex-start;gap:6px;padding:3px 6px;border-radius:6px;cursor:pointer}
.node:hover{background:var(--panel)}.node.sel{background:var(--panel);outline:1px solid var(--line)}
.kids{margin-left:18px;border-left:1px dashed var(--line);padding-left:6px}
.tog{width:14px;color:var(--ink3);flex:none;user-select:none}
.gate{font-size:10.5px;font-weight:700;letter-spacing:.04em;padding:1px 5px;border-radius:4px;background:var(--chip);color:var(--ink2);flex:none;margin-top:2px}
.txt{flex:1}.dead>.node .txt{opacity:.42}.blocked .txt{text-decoration:line-through;text-decoration-color:var(--blocked)}
.ev{font-size:11px;padding:1px 7px;border-radius:10px;flex:none;margin-top:1px;border:1px solid transparent}
.ev.documented{background:var(--doc);color:#fff}.ev.plausible{background:var(--pla);color:#fff}
.ev.speculative{background:var(--spe);color:var(--ink)}
.flag{font-size:11px;color:var(--blocked);flex:none;margin-top:1px}
.rv{font-size:11px;color:var(--ink3);flex:none;margin-top:2px}
h2{font-size:14px;margin:18px 0 6px}h2:first-child{margin-top:0}
.k{color:var(--ink2);font-size:12px;margin-top:10px}.q{border-left:3px solid var(--accent);padding:4px 10px;margin:6px 0;color:var(--ink2);font-style:italic}
.ctl{display:flex;gap:6px;align-items:center;font-size:12.5px;padding:2px 0}.ctl small{color:var(--ink3);margin-left:auto}
table{border-collapse:collapse;font-size:12.5px;width:100%}td,th{padding:3px 6px;border-bottom:1px solid var(--line);text-align:left}
.legend{display:flex;gap:10px;align-items:center;font-size:12px;color:var(--ink2)}
details.help{margin-top:14px;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:9px 14px;font-size:12.5px;color:var(--ink2);max-width:1000px}
details.help summary{cursor:pointer;font-weight:600;color:var(--ink);font-size:13px;list-style:none}
details.help summary::-webkit-details-marker{display:none}
details.help summary::before{content:'▸ ';color:var(--ink3)}details.help[open] summary::before{content:'▾ '}
details.help p{margin:9px 0 0}details.help b{color:var(--ink)}
details.help .ev,details.help .gate,details.help .rv{margin:0 2px;position:relative;top:-1px}
.strike{text-decoration:line-through;text-decoration-color:var(--blocked)}
footer{padding:14px 24px;color:var(--ink3);font-size:12px;border-top:1px solid var(--line)}
@media (max-width:800px){main{grid-template-columns:1fr}#tree{border-right:0}}
</style></head><body>
<header><h1>How could a state attacker steal frontier model weights?</h1>
<div class="sub">An AND/OR attack tree drafted by an LLM from RAND's nine category names, graded against a fixed set of public sources (every quote checked by script), and overlaid with SL5 Standard controls. Detail is kept at the level of RAND's public report. Run: <span id="run"></span></div>
<details class="help" open><summary>How to read this tree</summary>
<p><b>The tree.</b> The line at the top is the attacker's goal; each level breaks it into steps. A node marked <span class="gate">OR</span> is achieved if <b>any one</b> child is; <span class="gate">AND</span> needs <b>all</b> of its children together. The deepest items (no triangle) are <b>leaves</b> — single concrete attack steps. Click a triangle to fold a branch; click any node to see its evidence and controls on the right.</p>
<p><b>Evidence.</b> Each step is graded against the fixed public sources: <span class="ev documented">documented</span> a source describes it happening or as an established technique · <span class="ev plausible">plausible</span> sources support the ingredients but not the exact step · <span class="ev speculative">speculative</span> no source supports it. A red <b>⚑</b> means the agent's supporting quote <b>failed</b> the script's verbatim check, so the label was downgraded — select the node to see the quote and its source.</p>
<p><b>RAND &amp; beyond.</b> Grey tags on a leaf (e.g. <span class="rv">V34</span>) are the RAND vectors it matches; <span class="rv">beyond RAND</span> marks a step matching none of RAND's 38 — those are often the most interesting.</p>
<p><b>SL5 controls.</b> A leaf shown <span class="strike">struck through</span> is stopped by a currently-enabled SL5 control, and a <span style="opacity:.45">dimmed</span> branch is one that is no longer reachable. Untick controls on the right (or use <b>All on / All off</b>) to see which paths each one was holding shut; the banner, top-right, counts how many attack paths stay open.</p>
</details>
<div class="tiles" id="tiles"></div></header>
<div class="bar"><span>SL5 controls:</span><button id="allOn" class="on">All on</button><button id="allOff">All off</button>
<span>Show:</span><select id="filter"><option value="">all nodes</option><option>documented</option><option>plausible</option><option>speculative</option><option value="open">reachable leaves only</option></select>
<span class="legend"><span class="ev documented">documented</span><span class="ev plausible">plausible</span><span class="ev speculative">speculative</span><span class="gate">AND</span>all needed<span class="gate">OR</span>any one</span>
<span id="banner"></span></div>
<main><div id="tree"></div><div id="side"></div></main>
<footer>Sources: Nevo et al. (2024), Securing AI Model Weights, RAND RR-A2849-1; Thiergart et al. (2026), SL5 Standard for AI Security v0.1, arXiv:2605.08449; evidence passages as cited per node.</footer>
<script id="data" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent);
const nodes=D.tree.nodes, by={}, kids={};nodes.forEach(n=>{by[n.id]=n;kids[n.id]=[]});
nodes.forEach(n=>{if(n.parent&&kids[n.parent])kids[n.parent].push(n.id)});
const root=nodes.find(n=>!n.parent).id, isLeaf=id=>!kids[id].length;
const leafCtl={};Object.entries(D.tags||{}).forEach(([k,v])=>leafCtl[k]=v.map(c=>c.control_id));
const allCtl=Object.keys(D.controls), enabled=new Set(allCtl);
const imp={};((D.sl5||{}).control_importance||[]).forEach(r=>imp[r.control_id]=r.attack_sets_opened_if_removed);
const collapsed=new Set();let sel=root;
document.getElementById('run').textContent=D.run;
function blocked(id){return isLeaf(id)&&(leafCtl[id]||[]).some(c=>enabled.has(c))}
function reach(){const m={};const go=id=>{if(id in m)return m[id];const ch=kids[id];let v;
 if(!ch.length)v=!blocked(id);else if(by[id].gate==='AND'){v=true;ch.forEach(c=>{if(!go(c))v=false})}else{v=false;ch.forEach(c=>{if(go(c))v=true})}
 return m[id]=v};go(root);return m}
function sets(){const memo={},CAP=20000;const go=id=>{if(memo[id])return memo[id];const ch=kids[id];let r;
 if(!ch.length)r=[[id]];else if(by[id].gate==='AND'){r=[[]];ch.forEach(c=>{const o=go(c),n=[];r.forEach(a=>o.forEach(b=>{if(n.length<CAP)n.push([...new Set(a.concat(b))])}));r=n})}
 else{r=[];ch.forEach(c=>go(c).forEach(s=>{if(r.length<CAP)r.push(s)}))}return memo[id]=r};return go(root)}
const ALL=sets();
function esc(s){return String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function tiles(){const s=D.scores||{},ev=Object.values(D.evidence||{}),cl=ev.filter(e=>['documented','plausible'].includes(e.model_label)).length,
 ok=ev.filter(e=>e.verified).length,leaves=nodes.filter(n=>isLeaf(n.id)).length,res=ALL.filter(a=>!a.some(blocked)).length;
 const t=[[leaves,'attack steps (leaves)'],[(s.rand_covered??'–')+' / 38','RAND vectors rediscovered'],
 [(s.beyond_rand_leaves||[]).length,'leaves beyond RAND\'s list'],[cl?Math.round(100*ok/cl)+'%':'–','agent quotes verified ('+ok+'/'+cl+')'],
 [res+' / '+ALL.length,'attack paths open with current controls']];
 document.getElementById('tiles').innerHTML=t.map(([b,s])=>`<div class="tile"><b>${b}</b><span>${s}</span></div>`).join('')}
function render(){const m=reach(),f=document.getElementById('filter').value;
 const show=id=>{if(!f)return true;const e=(D.evidence[id]||{}).label;
  const self=f==='open'?(isLeaf(id)&&m[id]):(e===f);return self||kids[id].some(show)};
 const row=id=>{const n=by[id],e=D.evidence[id]||{},leaf=isLeaf(id);if(!show(id))return'';
  const ch=kids[id],open=!collapsed.has(id);
  return `<div class="${m[id]?'':'dead'}"><div class="node ${sel===id?'sel':''} ${blocked(id)?'blocked':''}" data-id="${id}">
  <span class="tog" data-t="${id}">${ch.length?(open?'▾':'▸'):''}</span>
  ${leaf?'':`<span class="gate">${n.gate==='AND'?'AND':'OR'}</span>`}<span class="txt">${esc(n.text)}</span>
  ${e.label&&n.parent?`<span class="ev ${e.label}">${e.label}</span>`:''}${e.flag&&e.flag!=='missing'?`<span class="flag" title="${esc(e.flag)}">⚑</span>`:''}
  ${leaf&&(D.rand[id]||[]).length?`<span class="rv">${(D.rand[id]).join(' ')}</span>`:''}${leaf&&!(D.rand[id]||[]).length&&D.rand[id]?'<span class="rv">beyond RAND</span>':''}
  </div>${ch.length&&open?`<div class="kids">${ch.map(row).join('')}</div>`:''}</div>`};
 document.getElementById('tree').innerHTML=row(root);
 const open=ALL.filter(a=>!a.some(blocked)).length;
 document.getElementById('banner').innerHTML=m[root]?`<span style="color:var(--blocked)">Weights reachable: ${open} of ${ALL.length} attack paths open</span>`:'All modelled attack paths blocked';
 tiles();side()}
function side(){const n=by[sel],e=D.evidence[sel]||{},leaf=isLeaf(sel),tg=(D.tags||{})[sel]||[];
 let h=`<h2>${esc(n.text)}</h2><div class="k">${leaf?'Attack step (leaf)':(n.gate==='AND'?'AND: all children needed':'OR: any child suffices')}${n.category?' · branch: '+esc(n.category):''}</div>`;
 if(n.parent){h+=`<div class="k">Evidence: ${e.label?`<span class="ev ${e.label}">${e.label}</span>`:'–'} ${e.model_label&&e.model_label!==e.label?`(agent said ${e.model_label}; downgraded: ${esc(e.flag)})`:''}</div>`;
  if(e.quote)h+=`<div class="q">“${esc(e.quote)}”</div><div class="k">${e.verified?'✓ quote found verbatim in ':'✗ quote not verified · cited '}${e.source_url?`<a href="${esc(e.source_url)}" target="_blank" rel="noopener">${esc(e.source_title)}</a>`:esc(e.passage_id)}</div>`;
  if(e.reason)h+=`<div class="k">Reason: ${esc(e.reason)}</div>`}
 if(leaf){h+=`<div class="k">RAND vectors: ${(D.rand[sel]||[]).map(v=>esc(D.vectors[v])).join('; ')||'none (beyond RAND\'s list)'}</div>`;
  h+=`<div class="k">Blocking SL5 controls: ${tg.length?'':'none in the Standard'}</div>`+tg.map(c=>`<div class="q" style="font-style:normal"><b>${c.control_id}</b> ${esc(D.controls[c.control_id]||'')}<br><i>“${esc(c.quote)}”</i></div>`).join('')}
 const g=(D.sl5||{}).greedy_min_control_set||[];
 h+=`<h2>SL5 controls</h2><div class="k" style="margin-top:0">Untick a control to see which paths it was holding shut. Number = attack paths that open if only that control is removed.</div>`;
 h+=allCtl.filter(c=>Object.values(leafCtl).some(l=>l.includes(c))).sort((a,b)=>(imp[b]||0)-(imp[a]||0)).map(c=>`<label class="ctl"><input type="checkbox" data-c="${c}" ${enabled.has(c)?'checked':''}> <b>${c}</b> ${esc(D.controls[c])}<small>${imp[c]||0}</small></label>`).join('');
 if(g.length)h+=`<h2>Smallest set found (greedy)</h2><table><tr><th>Control</th><th>Paths newly blocked</th></tr>${g.map(r=>`<tr><td>${r.control_id} ${esc(D.controls[r.control_id]||'')}</td><td>${r.newly_blocked}</td></tr>`).join('')}</table>`;
 document.getElementById('side').innerHTML=h}
document.getElementById('tree').addEventListener('click',ev=>{const t=ev.target.closest('[data-t]');if(t&&kids[t.dataset.t].length){collapsed.has(t.dataset.t)?collapsed.delete(t.dataset.t):collapsed.add(t.dataset.t);render();return}
 const n=ev.target.closest('.node');if(n){sel=n.dataset.id;render()}});
document.getElementById('side').addEventListener('change',ev=>{const c=ev.target.dataset.c;if(!c)return;ev.target.checked?enabled.add(c):enabled.delete(c);
 document.getElementById('allOn').classList.toggle('on',enabled.size===allCtl.length);document.getElementById('allOff').classList.toggle('on',!enabled.size);render()});
document.getElementById('allOn').onclick=()=>{allCtl.forEach(c=>enabled.add(c));allOn.classList.add('on');allOff.classList.remove('on');render()};
document.getElementById('allOff').onclick=()=>{enabled.clear();allOff.classList.add('on');allOn.classList.remove('on');render()};
document.getElementById('filter').onchange=render;render();
</script></body></html>"""
