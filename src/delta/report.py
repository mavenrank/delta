"""A single self-contained HTML dashboard (no server, no build step)."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from delta.projects import Project


def render(projects: list[Project], snaps: dict[str, dict], stale_days: int) -> str:
    data = {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "staleDays": stale_days,
        "machines": {m: s.get("taken_at", "") for m, s in snaps.items()},
        "projects": [p.summary() for p in projects],
    }
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("/*DATA*/null", payload)


def write(path: Path, html: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Delta</title>
<style>
:root{--bg:#f6f7f9;--panel:#fff;--text:#1d2129;--muted:#69707d;--line:#e3e6eb;--accent:#2f6feb;--warn:#b7791f;--bad:#c53030;--ok:#2f855a;--chip:#eef1f5}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#0f1115;--panel:#171a21;--text:#e6e8ec;--muted:#9097a3;--line:#262b35;--accent:#6ea8fe;--warn:#e0a84f;--bad:#f07178;--ok:#7bd88f;--chip:#20242d}}
:root[data-theme=dark]{--bg:#0f1115;--panel:#171a21;--text:#e6e8ec;--muted:#9097a3;--line:#262b35;--accent:#6ea8fe;--warn:#e0a84f;--bad:#f07178;--ok:#7bd88f;--chip:#20242d}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif}
header{display:flex;flex-wrap:wrap;gap:12px;align-items:center;padding:14px 16px;border-bottom:1px solid var(--line);background:var(--panel);position:sticky;top:0;z-index:2}
h1{font-size:18px;margin:0 8px 0 0;letter-spacing:.5px}.muted{color:var(--muted)}
input,select,button{font:inherit;color:inherit;background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:6px 10px}
button{cursor:pointer}button.on{background:var(--accent);color:#fff;border-color:var(--accent)}
main{padding:12px 16px}table{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);white-space:nowrap}th{font-size:12px;color:var(--muted);font-weight:600;cursor:pointer}
tbody tr{cursor:pointer}tbody tr:hover{background:var(--chip)}td.name{font-weight:600;white-space:normal}
.chip{display:inline-block;padding:1px 7px;border-radius:10px;background:var(--chip);font-size:12px;margin-right:4px}
.f-dirty,.f-behind{color:var(--warn)}.f-unpushed{color:var(--accent)}.f-error,.f-desync{color:var(--bad)}
.s-active{color:var(--ok)}.s-idea{color:var(--accent)}.s-paused,.s-deprecated{color:var(--warn)}.s-archived,.s-done{color:var(--muted)}
aside{position:fixed;top:0;right:0;height:100%;width:min(560px,100%);background:var(--panel);border-left:1px solid var(--line);box-shadow:-8px 0 24px #0003;transform:translateX(100%);transition:transform .18s;overflow:auto;padding:18px;z-index:3}
aside.open{transform:none}aside h2{margin:0 0 4px}.card{border:1px solid var(--line);border-radius:8px;padding:10px;margin:10px 0}
.card h4{margin:0 0 4px}code{font-size:12px;word-break:break-all}ul{margin:4px 0;padding-left:18px}a{color:var(--accent)}
@media (max-width:700px){.hide-sm{display:none}}
</style></head><body>
<header><h1>Δ Delta</h1>
<input id="q" placeholder="Search projects, tags, paths" size="28">
<select id="machine"><option value="">All machines</option></select>
<span id="statuses"></span>
<button id="attn">Needs attention</button>
<span class="muted" id="meta"></span>
<button id="theme" title="Toggle theme">◐</button></header>
<main><table><thead><tr><th data-k="name">Project</th><th data-k="status">Status</th><th class="hide-sm" data-k="machines">Machines</th>
<th class="hide-sm">Branch</th><th data-k="last_activity">Last activity</th><th class="hide-sm" data-k="threads">Threads</th><th>Flags</th></tr></thead>
<tbody id="rows"></tbody></table><p class="muted" id="count"></p></main>
<aside id="drawer" aria-label="Project details"></aside>
<script>
const D=/*DATA*/null, $=s=>document.querySelector(s), esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"})[c]);
const ago=t=>{if(!t)return"-";const s=Date.now()/1e3-t;for(const[u,n]of[["y",31536e3],["mo",2592e3],["d",864e2],["h",36e2],["m",60]])if(s>=n)return Math.floor(s/n)+u+" ago";return"just now"};
const iso=v=>v?Date.parse(v)/1e3:0, HIDDEN=["done","deprecated","archived"];
let state={status:"open",attn:false,sort:"last_activity",dir:-1};
try{const t=localStorage.getItem("delta-theme");if(t)document.documentElement.dataset.theme=t}catch(e){}
$("#theme").onclick=()=>{const r=document.documentElement,n=(r.dataset.theme||(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"))==="dark"?"light":"dark";r.dataset.theme=n;try{localStorage.setItem("delta-theme",n)}catch(e){}};
$("#meta").textContent=Object.entries(D.machines).map(([m,t])=>m+" "+ago(iso(t))).join(" · ");
for(const m of Object.keys(D.machines))$("#machine").insertAdjacentHTML("beforeend",`<option>${esc(m)}</option>`);
for(const s of["open","idea","active","paused","hidden","all"])$("#statuses").insertAdjacentHTML("beforeend",`<button data-s="${s}">${s}</button> `);
const stale=p=>p.checkouts.length&&p.last_activity<Date.now()/1e3-D.staleDays*864e2;
function visible(p){const q=$("#q").value.toLowerCase(),m=$("#machine").value,s=state.status;
 if(s==="open"&&HIDDEN.includes(p.status))return false; if(s==="hidden"&&!HIDDEN.includes(p.status))return false;
 if(!["open","hidden","all"].includes(s)&&p.status!==s)return false; if(m&&!p.machines.includes(m))return false;
 if(state.attn&&!p.flags.some(f=>f!=="stash"&&f!=="no remote"))return false;
 return!q||[p.id,p.name,p.description,p.tags.join(" "),p.keys.join(" "),...p.checkouts.map(c=>c.path)].join(" ").toLowerCase().includes(q)}
function draw(){const k=state.sort,ps=D.projects.filter(visible).sort((a,b)=>{const x=k==="threads"?a.threads.length:k==="machines"?a.machines.length:a[k],y=k==="threads"?b.threads.length:k==="machines"?b.machines.length:b[k];return(x>y?1:x<y?-1:0)*state.dir});
 $("#rows").innerHTML=ps.map(p=>`<tr data-id="${esc(p.id)}"><td class="name">${esc(p.name)}${p.private?' <span class="chip">private</span>':""}<div class="muted">${esc(p.description)}</div></td>
 <td class="s-${esc(p.status)}">${esc(p.status||"-")}${stale(p)&&(!p.status||p.status==="active")?' <span class="muted">stale</span>':""}</td>
 <td class="hide-sm">${esc(p.machines.join(", ")||"none")}</td><td class="hide-sm">${esc(p.checkouts[0]?.branch||"")}</td>
 <td>${ago(p.last_activity)}</td><td class="hide-sm">${p.threads.length||""}</td><td>${p.flags.map(f=>`<span class="chip f-${f}">${f}</span>`).join("")}</td></tr>`).join("");
 $("#count").textContent=`${ps.length} of ${D.projects.length} projects · generated ${new Date(D.generated).toLocaleString()}`;
 document.querySelectorAll("#statuses button").forEach(b=>b.classList.toggle("on",b.dataset.s===state.status));$("#attn").classList.toggle("on",state.attn)}
function checkout(c){if(!c.git)return`<div class="card"><h4>${esc(c.machine)}</h4><code>${esc(c.path)}</code><div class="muted">Not a Git repository · modified ${ago(c.last_commit)}</div></div>`;
 if(c.error)return`<div class="card"><h4>${esc(c.machine)}</h4><code>${esc(c.path)}</code><div class="f-error">${esc(c.error.split("\n")[0])}</div></div>`;
 const st=[c.changed&&c.changed+" changed",c.untracked&&c.untracked+" untracked",c.stashes&&c.stashes+" stashed",(c.ahead||c.behind)&&`+${c.ahead}/-${c.behind} vs ${c.upstream}`].filter(Boolean).join(", ")||"clean";
 const br=(c.branches||[]).map(b=>`<li>${esc(b.name)} <span class="muted">${b.gone?"upstream deleted":b.upstream?`+${b.ahead}/-${b.behind} ${esc(b.upstream)}`:b.on_remote?.length?"no upstream (on "+esc(b.on_remote.join(", "))+")":"local only"}</span></li>`).join("");
 const ro=(c.remote_only||[]).map(r=>`<li>${esc(r)} <span class="muted">remote only</span></li>`).join("");
 return`<div class="card"><h4>${esc(c.machine)} · ${esc(c.branch||"detached")}</h4><code>${esc(c.path)}</code><div>${esc(st)}</div>
 <div class="muted">${ago(c.last_commit)} — ${esc(c.subject)}</div><ul>${br}${ro}</ul>
 <div class="muted">${Object.entries(c.remotes||{}).map(([n,u])=>esc(n)+": "+esc(u)).join("<br>")}</div></div>`}
function openP(id){const p=D.projects.find(p=>p.id===id);if(!p)return;const link=l=>/^(https?|t3-thread):/.test(l)?`<a href="${esc(l)}">${esc(l)}</a>`:esc(l);
 $("#drawer").innerHTML=`<button onclick="closeD()" style="float:right">Close</button><h2>${esc(p.name)}</h2>
 <div class="muted">${esc(p.id)} · <span class="s-${esc(p.status)}">${esc(p.status||"untracked")}</span>${p.successor?" · successor: "+esc(p.successor):""}</div>
 <p>${esc(p.description)}</p>${p.tags.map(t=>`<span class="chip">${esc(t)}</span>`).join("")}
 ${p.notes?`<div class="card"><h4>Notes</h4><div style="white-space:pre-wrap">${esc(p.notes)}</div></div>`:""}
 ${p.links.length?`<div class="card"><h4>Links</h4><ul>${p.links.map(l=>`<li>${link(l)}</li>`).join("")}</ul></div>`:""}
 <h3>Copies</h3>${p.checkouts.map(checkout).join("")||'<p class="muted">No code yet.</p>'}
 ${p.threads.length?`<h3>Threads</h3><ul>${p.threads.slice().sort((a,b)=>b.updated_at.localeCompare(a.updated_at)).map(t=>`<li>${t.link?`<a href="${esc(t.link)}">${esc(t.title)}</a>`:esc(t.title)} <span class="muted">${esc(t.machine)} · ${ago(iso(t.updated_at))}${t.archived?" · archived":""}</span></li>`).join("")}</ul>`:""}`;
 $("#drawer").classList.add("open");history.replaceState(null,"","#"+encodeURIComponent(id))}
function closeD(){$("#drawer").classList.remove("open");history.replaceState(null,"","#")}
$("#rows").onclick=e=>{const r=e.target.closest("tr");if(r)openP(r.dataset.id)};
document.onkeydown=e=>{if(e.key==="Escape")closeD();if(e.key==="/"&&document.activeElement!==$("#q")){e.preventDefault();$("#q").focus()}};
$("#q").oninput=draw;$("#machine").onchange=draw;$("#attn").onclick=()=>{state.attn=!state.attn;draw()};
$("#statuses").onclick=e=>{if(e.target.dataset.s){state.status=e.target.dataset.s;draw()}};
document.querySelector("thead").onclick=e=>{const k=e.target.dataset.k;if(k){state.dir=state.sort===k?-state.dir:-1;state.sort=k;draw()}};
draw();if(location.hash.length>1)openP(decodeURIComponent(location.hash.slice(1)));
</script></body></html>
"""
