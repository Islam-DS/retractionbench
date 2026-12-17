"""Is missing retraction status specific to PubMed? Post hoc analysis, prompted by the journal
editors' pre-submission question (December 2026) about why only PubMed was examined.

For the same 298 random-sample records used in the manuscript, compares two machine-readable
signals on the retracted paper's own record:
  PubMed   -- the 'Retracted Publication' publication type (existing classification);
  Crossref -- a retraction, withdrawal or removal deposited by the PUBLISHER: an `updated-by` or
              `update-to` entry of that type with source 'publisher', or a `relation` key of that
              type. Entries with source 'retraction-watch' are ignored: they are copies of the
              reference list itself, so counting them would be circular (as for OpenAlex).

Uses only responses cached on 4 October 2026; nothing is re-queried. Also reports (a) the PubMed
rate by retraction period, (b) the sample rates scaled to the 29,500-record frame, and (c) how the
prespecified corroboration rule, which read `update-to` but not `updated-by`, would change if it
had read both. Writes results/cross_source_status.{json,md} (refuses to overwrite).
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "paper/insights"))
from make_audit_figure import BROAD_UPGRADES, WRONG_PMID_EXCLUDED, random_counts, wilson  # noqa: E402

RAW = ROOT / "data/interim/phase5_part_b_raw_responses_v2.jsonl"
CHECK = ROOT / "results/phase5_part_b_scaled_check_v2.json"
SENS = ROOT / "results/gap_proportion_sensitivity.json"
OUT_JSON = ROOT / "results/cross_source_status.json"
OUT_MD = ROOT / "results/cross_source_status.md"
FRAME = 29_500  # results/phase5_part_b_scaled_check_v2.md, 'Final population'
STATUS = re.compile(r"retract|withdraw|removal", re.I)


def publisher_deposited(msg: dict) -> bool:
    updates = (msg.get("updated-by") or []) + (msg.get("update-to") or [])
    if any(u.get("source") == "publisher" and STATUS.search(u.get("type", "")) for u in updates):
        return True
    return any(STATUS.search(k) for k in (msg.get("relation") or {}))


def prop(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "p": k / n, "ci95_wilson": [lo, hi]}


def fmt(d: dict) -> str:
    lo, hi = d["ci95_wilson"]
    return f"{d['k']}/{d['n']} = {d['p']:.1%} (95% CI {lo:.1%} to {hi:.1%})"


def main() -> None:
    for p in (OUT_JSON, OUT_MD):
        if p.exists():
            raise SystemExit(f"{p.name} exists -- not overwriting.")
    crossref = {}
    with RAW.open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["source"] == "crossref":
                crossref[r["key"]] = r["response"]["message"]
    recs = [
        x
        for x in json.loads(CHECK.read_text(encoding="utf-8"))["results"]
        if not x["classification"].startswith("unresolved") and x["pmid"] != WRONG_PMID_EXCLUDED
    ]
    counts = random_counts()
    assert len(recs) == counts["n"]

    both = [x for x in recs if x["doi"] in crossref]
    dep = {x["pmid"]: publisher_deposited(crossref[x["doi"]]) for x in both}
    cross = {
        "pubmed_tag_and_publisher_deposit": sum(not x["is_gap"] and dep[x["pmid"]] for x in both),
        "pubmed_tag_only": sum(not x["is_gap"] and not dep[x["pmid"]] for x in both),
        "publisher_deposit_only": sum(x["is_gap"] and dep[x["pmid"]] for x in both),
        "neither": sum(x["is_gap"] and not dep[x["pmid"]] for x in both),
    }
    n = len(both)
    periods = {}
    for name, lo, hi in (("up to 2015", 0, 2015), ("2016-2020", 2016, 2020), ("2021-2026", 2021, 2026)):
        g = [x for x in recs if lo <= int(x["year"]) <= hi]
        periods[name] = prop(sum(x["is_gap"] for x in g), len(g))

    sens = json.loads(SENS.read_text(encoding="utf-8"))
    weighted = next(v for k, v in sens.items() if "weight" in k.lower())
    strict = prop(counts["strict"], counts["n"])
    newly = sorted(
        x["pmid"] for x in both if x["is_gap"] and dep[x["pmid"]] and x["classification"] != "gap_independent_evidence"
    )
    out = {
        "n_records": len(recs),
        "n_without_crossref_record": len(recs) - n,
        "pubmed_tag_missing": prop(cross["publisher_deposit_only"] + cross["neither"], n),
        "publisher_deposit_missing": prop(cross["pubmed_tag_only"] + cross["neither"], n),
        "missing_both": prop(cross["neither"], n),
        "cross_classification": cross,
        "pubmed_gap_by_retraction_period": periods,
        "frame": FRAME,
        "design_weighted_input": weighted,
        "strict_scaled_to_frame": [FRAME * v for v in (strict["p"], *strict["ci95_wilson"])],
        "gap_cases_corroborated_if_updated_by_also_read": newly,
        "of_which_already_in_broad_rule": sorted(set(newly) & BROAD_UPGRADES),
    }
    OUT_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")
    md = [
        "# Is missing retraction status specific to PubMed?",
        "",
        "Generated by `scripts/cross_source_status.py` from responses cached on 4 October 2026.",
        "Post hoc; not prespecified.",
        "",
        f"- Random-sample records: {len(recs)}; without a Crossref record or DOI: {len(recs) - n}; compared: {n}",
        f"- PubMed tag missing: {fmt(out['pubmed_tag_missing'])}",
        f"- Publisher-deposited retraction status missing in Crossref: {fmt(out['publisher_deposit_missing'])}",
        f"- Missing from both: {fmt(out['missing_both'])}",
        f"- Cross-classification: {cross}",
        "",
        "PubMed tag missing, by retraction period (all random-sample records):",
        *[f"- {k}: {fmt(v)}" for k, v in periods.items()],
        "",
        f"Scaled to the {FRAME:,}-record frame:",
        f"- Design-weighted disagreement rate input: {weighted}",
        f"- Corroborated (strict) share: {[round(v) for v in out['strict_scaled_to_frame']]}",
        "",
        "Prespecified corroboration rule read `update-to` only. Gap cases that would also be",
        f"corroborated if `updated-by` were read: {newly}; already counted by the broad rule: "
        f"{out['of_which_already_in_broad_rule']}",
        "",
    ]
    OUT_MD.write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
