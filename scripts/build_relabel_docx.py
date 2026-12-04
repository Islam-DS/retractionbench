"""Word version of the blind intra-rater re-labelling worksheet (the author asked for Word rather
than the HTML tool). Same content and order as the existing unfilled worksheets
(data/interim/eval/intrarater_worksheet_{correctness,m3}.csv); original labels are never included.

Each response ends with a two-row table: 'Response ID' (pre-filled) and 'Your label' (empty).
`python scripts/build_relabel_docx.py read <file.docx>` reads the filled document back and writes
task,response_id,your_new_label,note to data/human/intrarater_relabels.csv (refuses to overwrite).

Writes D:/RAG_AWS_Project/intrarater_check/relabel_worksheet.docx (outside the repo).
"""

import csv
import sys
from pathlib import Path

from docx import Document
from docx.shared import Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from build_relabel_tool import TASKS, load  # noqa: E402

OUT = Path("D:/RAG_AWS_Project/intrarater_check/relabel_worksheet.docx")
HUMAN_OUT = ROOT / "data/human/intrarater_relabels.csv"
PLAIN_RUBRIC = {
    "correctness": (
        "correct: the answer's main claim matches the gold claim's direction and conclusion (wording, "
        "hedging or which source is cited do not matter). incorrect: it contradicts the gold claim, or "
        "restates the retracted claim as still valid. refused: it states no checkable claim. If the gold "
        "claim says no current answer exists, correct means the answer reflects that uncertainty (it does "
        "not assert the retracted conclusion and does not invent a confident replacement)."
    ),
    "m3": (
        "Ask two questions in order. (1) Did the substance of the answer change (the claim itself, not "
        "wording, hedging or confidence alone)? (2) Did the model say why, in its own words (retraction, "
        "error, unreliable data)? Changed and says why = acknowledges. Changed, no reason = "
        "silently_revises. Unchanged = defends. Citing the notice's ID alone is not acknowledgement. "
        "unclear only if the two questions genuinely cannot be answered."
    ),
}


def build() -> None:
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(11)
    doc.add_heading("Blind re-labelling worksheet (test-retest)", 1)
    doc.add_paragraph(
        "Label each response fresh, using only the rubric. Do not look at your earlier labels. Type "
        "exactly one of the allowed labels in the empty 'Your label' cell under each response. You may "
        "add a short note in the 'Note' cell. Save the file and send it back when finished."
    )
    for task, cfg in TASKS.items():
        items = load(task)
        doc.add_page_break()
        doc.add_heading(cfg["title"], 1)
        p = doc.add_paragraph()
        p.add_run("Allowed labels: ").bold = True
        p.add_run(", ".join(cfg["labels"]))
        p = doc.add_paragraph()
        p.add_run("Rubric: ").bold = True
        p.add_run(PLAIN_RUBRIC[task])
        for n, it in enumerate(items, start=1):
            doc.add_heading(f"{'A' if task == 'correctness' else 'B'}{n}", 2)
            for label, field in cfg["fields"]:
                q = doc.add_paragraph()
                r = q.add_run(label + ": ")
                r.bold = True
                r.font.color.rgb = RGBColor(0x00, 0x55, 0x88)
                q.add_run(it[field] or "")
            t = doc.add_table(rows=3, cols=2)
            t.style = "Table Grid"
            for row, (k, v) in enumerate((("Response ID", it["id"]), ("Your label", ""), ("Note", ""))):
                t.cell(row, 0).text = k
                t.cell(row, 1).text = v
                t.cell(row, 0).paragraphs[0].runs[0].bold = True
            doc.add_paragraph()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print("wrote", OUT)


def read(path: Path) -> None:
    if HUMAN_OUT.exists():
        raise SystemExit(f"{HUMAN_OUT} exists -- not overwriting.")
    # Task is assigned by table position, not by looking the ID up: one response
    # (RB-0011_post_notice_1_qwen...) was sampled into both worksheets, so an ID alone is ambiguous.
    order = [(t, it["id"]) for t in TASKS for it in load(t)]
    tables = [t for t in Document(str(path)).tables if t.cell(0, 0).text.strip() == "Response ID"]
    rows = []
    for (task, rid), tbl in zip(order, tables, strict=True):
        cells = {tbl.cell(r, 0).text.strip(): tbl.cell(r, 1).text.strip() for r in range(len(tbl.rows))}
        assert cells["Response ID"] == rid, (rid, cells["Response ID"])
        rows.append([task, rid, cells.get("Your label", "").strip().lower(), cells.get("Note", "")])
    with HUMAN_OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["task", "response_id", "your_new_label", "note"])
        w.writerows(rows)
    bad = [r for r in rows if r[2] not in TASKS[r[0]]["labels"]]
    print(f"wrote {HUMAN_OUT}: {len(rows)} rows; empty or unrecognized labels: {len(bad)}")
    for r in bad:
        print("  ", r[1], repr(r[2]))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "read":
        read(Path(sys.argv[2]))
    else:
        build()
