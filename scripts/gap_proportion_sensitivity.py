"""Sensitivity analyses for the curated-vs-random gap comparison (post hoc, 2026-12, after a
second round of review-style feedback). Leaves results/gap_proportion_comparison.* untouched.

1. Overlap: three PMIDs appear in both the curated pool and the random sample, which breaks the
   independence assumed by Fisher's exact test. Repeat the comparison with them removed from the
   random sample.
2. Design weights: the random sample used proportional allocation by retraction year, then lost
   two records. Re-estimate the random-sample rate with stratum weights N_h / n_h (frame size over
   retained sample size per year) and a stratified bootstrap CI (10,000 resamples, seed 42).
3. Corroboration source breakdown for the curated pool's 10 strictly corroborated cases.

Writes results/gap_proportion_sensitivity.{json,md} (new files; refuses to overwrite).
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "paper/insights"))
sys.path.insert(0, str(ROOT / "scripts"))
from compare_gap_proportions import newcombe_diff_ci  # noqa: E402
from make_audit_figure import WRONG_PMID_EXCLUDED  # noqa: E402

OUT_JSON = ROOT / "results/gap_proportion_sensitivity.json"
OUT_MD = ROOT / "results/gap_proportion_sensitivity.md"


def main() -> None:
    for p in (OUT_JSON, OUT_MD):
        if p.exists():
            raise SystemExit(f"{p.name} exists -- not overwriting.")

    cur = pd.read_csv(ROOT / "data/interim/tier1_candidates_final3_verified.csv", dtype=str)
    cur_pmids = set(cur["pmid"])
    cur_gap = set(
        cur[(cur["pubmed_retracted_tag_confirmed"].str.lower() == "false") & cur["pubmed_lookup_error"].isna()]["pmid"]
    )
    k1, n1 = len(cur_gap), len(cur_pmids)

    res = json.loads((ROOT / "results/phase5_part_b_scaled_check_v2.json").read_text(encoding="utf-8"))["results"]
    rnd = [x for x in res if not x["classification"].startswith("unresolved") and x["pmid"] != WRONG_PMID_EXCLUDED]
    assert (len(rnd), sum(x["is_gap"] for x in rnd)) == (298, 16)

    # 1. Overlap
    overlap = sorted(cur_pmids & {x["pmid"] for x in rnd})
    rnd_no = [x for x in rnd if x["pmid"] not in overlap]
    k2o, n2o = sum(x["is_gap"] for x in rnd_no), len(rnd_no)
    d, lo, hi = newcombe_diff_ci(k1, n1, k2o, n2o)
    _, p_o = fisher_exact([[k1, n1 - k1], [k2o, n2o - k2o]])

    # 2. Design weights by retraction year
    alloc = json.loads(
        (ROOT / "data/interim/phase5_scaled_sample_v2_retraction_only.json").read_text(encoding="utf-8")
    )["allocation"]
    by_year: dict[str, list[int]] = defaultdict(list)
    for x in rnd:
        by_year[x["year"]].append(int(x["is_gap"]))
    frame_total = sum(alloc[y]["population_n"] for y in by_year)

    def weighted(groups: dict[str, list[int]]) -> float:
        return sum(alloc[y]["population_n"] * np.mean(v) for y, v in groups.items()) / frame_total

    w_est = weighted(by_year)
    rng = np.random.default_rng(42)
    boots = []
    for _ in range(10_000):
        g = {y: list(rng.choice(v, size=len(v), replace=True)) for y, v in by_year.items()}
        boots.append(weighted(g))
    w_lo, w_hi = np.percentile(boots, [2.5, 97.5])

    # 3. Corroboration source breakdown (curated, strict)
    diag = json.loads((ROOT / "results/phase5_27_gap_case_diagnosis_v2.json").read_text(encoding="utf-8"))
    src = Counter()
    for x in diag:
        if x["classification"] != "independent_evidence":
            continue
        pm = bool(x["pubmed_check"].get("title_text_flags_retraction"))
        cr = bool(
            x["crossref_check"].get("has_publisher_update_to") or x["crossref_check"].get("has_independent_relation")
        )
        src[
            "pubmed_text_and_publisher_crossref"
            if pm and cr
            else "pubmed_text_only"
            if pm
            else "publisher_crossref_only"
        ] += 1
    assert sum(src.values()) == 10

    out = {
        "status": "post hoc sensitivity analyses (2026-12); not prespecified",
        "overlap_pmids": overlap,
        "overlap_gap_cases": sorted(set(overlap) & cur_gap),
        "excluding_overlap": {
            "random_k": k2o,
            "random_n": n2o,
            "random_pct": k2o / n2o * 100,
            "difference_pp": d * 100,
            "difference_ci95_pp": [lo * 100, hi * 100],
            "fisher_p": p_o,
        },
        "design_weighted_random": {
            "estimate_pct": w_est * 100,
            "ci95_pct": [w_lo * 100, w_hi * 100],
            "unweighted_pct": 16 / 298 * 100,
            "method": "stratum weights N_h/n_h by retraction year; stratified bootstrap, 10,000, seed 42",
        },
        "curated_strict_corroboration_sources": dict(src),
    }
    OUT_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")
    OUT_MD.write_text(
        "# Gap-proportion comparison: sensitivity analyses\n\n"
        "Generated by `scripts/gap_proportion_sensitivity.py`. Post hoc; not prespecified.\n\n"
        f"- PMIDs in both samples: {len(overlap)} ({', '.join(overlap)}); gap cases among them: "
        f"{', '.join(out['overlap_gap_cases']) or 'none'}\n"
        f"- Excluding overlap from the random sample: {k2o}/{n2o} = {k2o / n2o * 100:.1f}%; "
        f"difference {d * 100:.1f} pp (95% CI {lo * 100:.1f} to {hi * 100:.1f}); Fisher p = {p_o:.2f}\n"
        f"- Design-weighted random-sample rate: {w_est * 100:.1f}% (95% CI {w_lo * 100:.1f} to "
        f"{w_hi * 100:.1f}); unweighted {16 / 298 * 100:.1f}%\n"
        f"- Curated-pool strict corroboration sources: {dict(src)}\n",
        encoding="utf-8",
    )
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
