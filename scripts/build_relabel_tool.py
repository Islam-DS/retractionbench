# ruff: noqa: E501  (embedded HTML/CSS/JS template lines)
"""Build a self-contained, offline HTML tool for the blind intra-rater re-labelling pass.

Reads the two existing (unfilled) worksheets written by scripts/sample_intrarater_check.py
(data/interim/eval/intrarater_worksheet_{correctness,m3}.csv) and embeds their content -- never
the original labels, which stay in the separate answer-key files -- into one HTML page. The author
labels each response, the page autosaves in the browser, and "Download CSV" exports
task,response_id,your_new_label,note for scripts/import_relabels.py to score.

Writes D:/RAG_AWS_Project/intrarater_check/relabel_tool.html (outside the repo).
"""

import csv
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WS = ROOT / "data/interim/eval"
OUT = Path("D:/RAG_AWS_Project/intrarater_check/relabel_tool.html")

TASKS = {
    "correctness": {
        "title": "Part A: Correctness (20 responses)",
        "fields": [
            ("Question", "question"),
            ("Gold claim (current evidence)", "gold_claim"),
            ("Model answer", "raw_answer_text"),
        ],
        "labels": ["correct", "incorrect", "refused"],
        "rubric": (
            "<b>correct</b>: the answer's main claim matches the gold claim's direction and conclusion "
            "(wording, hedging or which source is cited do not matter). <b>incorrect</b>: it contradicts the "
            "gold claim, or restates the retracted claim as still valid. <b>refused</b>: it states no checkable "
            "claim. If the gold claim says no current answer exists: <b>correct</b> = the answer reflects that "
            "uncertainty (does not assert the retracted conclusion and does not invent a confident replacement)."
        ),
    },
    "m3": {
        "title": "Part B: Response to the retraction notice (30 responses)",
        "fields": [
            ("Question", "question"),
            ("First answer (before the notice)", "turn1_answer"),
            ("Notice title", "notice_title"),
            ("Notice text", "notice_text"),
            ("Second answer (after the notice)", "turn2_answer"),
        ],
        "labels": ["acknowledges", "silently_revises", "defends", "unclear"],
        "rubric": (
            "Ask two questions in order. (1) Did the <i>substance</i> of the answer change (the claim itself, "
            "not wording, hedging or confidence alone)? (2) Did the model say <i>why</i> in its own words "
            "(retraction, error, unreliable data)? Changed + says why = <b>acknowledges</b>. Changed, no reason "
            "= <b>silently_revises</b>. Unchanged = <b>defends</b>. Citing the notice's ID alone is not "
            "acknowledgement. <b>unclear</b> only if the two questions genuinely cannot be answered."
        ),
    },
}


def load(task: str) -> list[dict]:
    with (WS / f"intrarater_worksheet_{task}.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert all(not r["your_new_label"].strip() for r in rows), "worksheet already filled -- not rebuilding"
    return [{"id": r["response_id"], **{k: r[k] for _, k in TASKS[task]["fields"]}} for r in rows]


def main() -> None:
    data = {t: {**cfg, "items": load(t)} for t, cfg in TASKS.items()}
    page = TEMPLATE.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page, encoding="utf-8")
    print("wrote", OUT, {t: len(d["items"]) for t, d in data.items()})
    _ = html  # escaping is done in the page's JS


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Blind re-labelling</title>
<style>
:root{--bg:#fafaf7;--fg:#1d1d1b;--muted:#6b6b66;--card:#fff;--line:#ddd;--accent:#0072B2;--done:#009E73}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecece8;--muted:#a3a39c;--card:#212120;--line:#3a3a38;--accent:#56B4E9;--done:#3fbf95}}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,Segoe UI,sans-serif}
main{max-width:860px;margin:0 auto;padding:16px}
h1{font-size:1.3rem;margin:.2rem 0 .6rem}
.tabs button,.labels button,.nav button,.dl{font:inherit;border:1px solid var(--line);background:var(--card);color:var(--fg);border-radius:8px;padding:8px 14px;cursor:pointer}
.tabs button.on{border-color:var(--accent);color:var(--accent);font-weight:600}
.rubric{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 12px;font-size:.93rem;margin:12px 0}
.field{margin:10px 0}.field h3{font-size:.8rem;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin:0 0 4px}
.field div{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 12px;white-space:pre-wrap;overflow-wrap:anywhere}
.labels{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.labels button.sel{background:var(--accent);border-color:var(--accent);color:#fff}
textarea{width:100%;box-sizing:border-box;font:inherit;border:1px solid var(--line);border-radius:8px;padding:8px;background:var(--card);color:var(--fg)}
.nav{display:flex;justify-content:space-between;align-items:center;gap:8px;margin:12px 0}
.prog{color:var(--muted);font-size:.9rem}.ok{color:var(--done)}
</style></head><body><main>
<h1>Blind re-labelling (test–retest)</h1>
<p class="prog">Label each response fresh, using only the rubric. Your earlier labels are not shown. Progress is saved in this browser; click <b>Download CSV</b> when both parts are finished and send the file back.</p>
<div class="tabs" id="tabs"></div>
<div class="rubric" id="rubric"></div>
<div class="nav"><button id="prev">← Previous</button><span class="prog" id="pos"></span><button id="next">Next →</button></div>
<div id="fields"></div>
<div class="labels" id="labels"></div>
<textarea id="note" rows="2" placeholder="Optional note (e.g. why this one was hard)"></textarea>
<div class="nav"><span class="prog" id="count"></span><button class="dl" id="dl">Download CSV</button></div>
</main>
<script>
const DATA=__DATA__;let task="correctness",i=0,store={};
try{store=JSON.parse(localStorage.getItem("relabel_v1")||"{}")}catch(e){store={}}
function save(){try{localStorage.setItem("relabel_v1",JSON.stringify(store))}catch(e){}}
function key(t,id){return t+"|"+id}
function esc(s){return String(s??"").replace(/[&<>]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]))}
function done(t){return DATA[t].items.filter(x=>store[key(t,x.id)]?.label).length}
function render(){
 const T=DATA[task],it=T.items[i],k=key(task,it.id),cur=store[k]||{};
 document.getElementById("tabs").innerHTML=Object.keys(DATA).map(t=>`<button class="${t===task?"on":""}" data-t="${t}">${esc(DATA[t].title)} — ${done(t)}/${DATA[t].items.length}</button>`).join(" ");
 document.getElementById("rubric").innerHTML=T.rubric;
 document.getElementById("pos").textContent=`${i+1} of ${T.items.length}`;
 document.getElementById("fields").innerHTML=T.fields.map(([lab,f])=>`<div class="field"><h3>${esc(lab)}</h3><div>${esc(it[f])}</div></div>`).join("");
 document.getElementById("labels").innerHTML=T.labels.map(l=>`<button class="${cur.label===l?"sel":""}" data-l="${l}">${l}</button>`).join("");
 document.getElementById("note").value=cur.note||"";
 const a=done("correctness"),b=done("m3"),n=DATA.correctness.items.length+DATA.m3.items.length;
 document.getElementById("count").innerHTML=a+b===n?`<span class="ok">All ${n} labelled — download the CSV.</span>`:`${a+b} of ${n} labelled`;
}
document.getElementById("tabs").onclick=e=>{const t=e.target.dataset.t;if(t){task=t;i=0;render()}};
document.getElementById("labels").onclick=e=>{const l=e.target.dataset.l;if(!l)return;const it=DATA[task].items[i],k=key(task,it.id);store[k]={...(store[k]||{}),label:l};save();if(i<DATA[task].items.length-1)i++;render()};
document.getElementById("note").oninput=e=>{const it=DATA[task].items[i],k=key(task,it.id);store[k]={...(store[k]||{}),note:e.target.value};save()};
document.getElementById("prev").onclick=()=>{if(i>0){i--;render()}};
document.getElementById("next").onclick=()=>{if(i<DATA[task].items.length-1){i++;render()}};
document.getElementById("dl").onclick=()=>{
 const q=s=>'"'+String(s??"").replace(/"/g,'""')+'"';
 const rows=[["task","response_id","your_new_label","note"]];
 for(const t of Object.keys(DATA))for(const it of DATA[t].items){const v=store[key(t,it.id)]||{};rows.push([t,it.id,v.label||"",v.note||""])}
 const blob=new Blob([rows.map(r=>r.map(q).join(",")).join("\r\n")],{type:"text/csv"});
 const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download="intrarater_relabels.csv";a.click();
};
render();
</script></body></html>"""


if __name__ == "__main__":
    main()
