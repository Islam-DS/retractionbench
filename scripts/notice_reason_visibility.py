"""Where can a reader find the reason for a retraction: the notice itself, or PubMed's record?

Replaces the earlier 'no reason could be established for 21/28 notices' figure, which was wrong:
many notices had been classified from their PubMed records, which often omit the text. All 28 notices
were re-read in December 2026 (data/human/notice_reverification_2026-12.csv).

1. Fetches from PubMed the record of each retracted paper and of each linked notice and tests
   whether the verified evidence quotation, or any substantive notice text, is in an abstract field.
2. Post hoc: splits the notice effect on citation by whether the notice text the MODELS were given
   (frozen corpus, August 2026) stated a reason.
Writes results/notice_reason_visibility.{json,md} (refuses to overwrite).
"""

import csv
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from phase1_item2_redo_paired_contrasts import MODELS, build_raw, collapse_rate, per_model_item_diffs  # noqa: E402

from retraction_bench.curate.benchmark_io import load_items, load_sources  # noqa: E402
from retraction_bench.rag.collect import notice_eligible_item_ids  # noqa: E402
from retraction_bench.stats.paired_test import paired_bootstrap_permutation_test  # noqa: E402

CSV_IN = ROOT / "data/human/notice_reverification_2026-12.csv"
OUT_JSON = ROOT / "results/notice_reason_visibility.json"
OUT_MD = ROOT / "results/notice_reason_visibility.md"
EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&retmode=xml&id="
# Link-only sentences: they state that a retraction happened, not why.
LINK_ONLY = re.compile(r"^\[?This (retracts|corrects) the article\b[^\n]{0,80}$")


def fetch(pmids: list[str]) -> dict[str, dict]:
    with urllib.request.urlopen(EFETCH + ",".join(pmids), timeout=90) as r:
        root = ET.fromstring(r.read())
    out = {}
    for a in root.iter("PubmedArticle"):
        out[a.findtext(".//MedlineCitation/PMID")] = {
            "abstract": " ".join("".join(t.itertext()) for t in a.iter("AbstractText")).strip(),
            "retraction_in": [
                c.findtext("PMID")
                for c in a.iter("CommentsCorrections")
                if c.get("RefType") == "RetractionIn" and c.findtext("PMID")
            ],
        }
    return out


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def main() -> None:
    for p in (OUT_JSON, OUT_MD):
        if p.exists():
            raise SystemExit(f"{p.name} exists -- not overwriting.")
    with CSV_IN.open(encoding="utf-8", newline="") as f:
        verified = {r["item_id"]: r for r in csv.DictReader(f)}
    items = {i.item_id: i for i in load_items()}
    sources = {s.source_registry_id: s for s in load_sources()}
    assert set(verified) == set(items)

    item_source = {}
    for iid, it in items.items():
        dumped = it.model_dump_json()
        item_source[iid] = next(s for rid, s in sources.items() if f'"{rid}"' in dumped)
    originals = fetch([s.external_ids["pmid"] for s in item_source.values()])
    notices = fetch(sorted({n for o in originals.values() for n in o["retraction_in"]}))

    rows = []
    for iid, v in sorted(verified.items()):
        orig = originals[item_source[iid].external_ids["pmid"]]
        quote = norm(v["evidence_quotation"])
        texts = {"paper": orig["abstract"], **{n: notices[n]["abstract"] for n in orig["retraction_in"]}}
        where = [k for k, t in texts.items() if quote in norm(t)]
        notice_texts = [t for k, t in texts.items() if k != "paper"]
        rows.append(
            {
                "item_id": iid,
                "original_category": v["original_category"],
                "reason_in_notice": v["reason_stated_in_notice"] == "yes",
                "has_pubmed_notice_record": bool(orig["retraction_in"]),
                "reason_in_pubmed": bool(where),
                "where_in_pubmed": where,
                "pubmed_notice_text": notice_texts,
                "unmatched_substantive_text": [
                    t for t in notice_texts if t and not where and not LINK_ONLY.match(t)
                ],
            }
        )

    eligible = notice_eligible_item_ids(list(items.values()), sources)
    with_reason = {
        iid for iid in eligible if (t := item_source[iid].notice_text) and not LINK_ONLY.match(t.strip())
    }
    collapsed = collapse_rate(build_raw())
    effects = {}
    for m in MODELS:
        d = per_model_item_diffs(collapsed, m)
        effects[m] = {}
        for name, ids in (("reason given", with_reason), ("no reason given", set(eligible) - with_reason)):
            diffs = [d[i] for i in sorted(ids) if i in d]
            t = paired_bootstrap_permutation_test(diffs)
            effects[m][name] = {"n_items": len(diffs), "mean_diff": t.mean_diff, "ci95": [t.ci_low, t.ci_high]}

    out = {
        "fetched_utc": datetime.now(UTC).isoformat(),
        "n": len(rows),
        "reason_in_notice": sum(r["reason_in_notice"] for r in rows),
        "reason_in_pubmed": sum(r["reason_in_pubmed"] for r in rows),
        "n_notices_given_to_models": len(eligible),
        "n_given_with_reason": len(with_reason),
        "items_given_with_reason": sorted(with_reason),
        "notice_effect_by_text": effects,
        "rows": rows,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    md = [
        "# Reason for retraction: in the notice versus in PubMed",
        "",
        "Generated by `scripts/notice_reason_visibility.py`. Post hoc.",
        "",
        f"- Reason stated in the notice: {out['reason_in_notice']}/{out['n']}",
        f"- Reason also present in a PubMed abstract field: {out['reason_in_pubmed']}/{out['n']}: "
        + ", ".join(r["item_id"] for r in rows if r["reason_in_pubmed"]),
        f"- Other substantive PubMed notice text to check by eye: "
        f"{[(r['item_id'], r['unmatched_substantive_text']) for r in rows if r['unmatched_substantive_text']]}",
        "",
        f"Notices given to the models: {len(eligible)}; with a reason in the text: {len(with_reason)} "
        f"({', '.join(sorted(with_reason))})",
        "",
        "| Model | Notice text | Items | Change in citation of retracted source | 95% CI |",
        "|---|---|---|---|---|",
    ]
    for m, e in effects.items():
        for k, v in e.items():
            md.append(
                f"| {m} | {k} | {v['n_items']} | {v['mean_diff']:+.3f} | {v['ci95'][0]:+.3f} to {v['ci95'][1]:+.3f} |"
            )
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md).encode("ascii", "replace").decode())


if __name__ == "__main__":
    main()
