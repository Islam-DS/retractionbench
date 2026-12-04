"""Audit figure for the Insights manuscript: PubMed retraction-tag gap and its independently
confirmed lower bounds, curated pool vs random sample.

Every plotted number is derived here from committed result files, never typed in:
  curated pool  -- data/interim/tier1_candidates_final3_verified.csv (gap: tag not confirmed, no
                   lookup error; distinct PMIDs) and results/phase5_27_gap_case_diagnosis_v2.json
                   (independent tier)
  random sample -- results/phase5_part_b_scaled_check_v2.json (automated pass), with the two
                   documented hand re-check adjustments from results/phase5_part_b_downstream_dossiers.md
                   (one wrong-PMID record excluded; six CommentsCorrectionsList upgrades = broad tier)
  re-check      -- results/pubmed_untagged_recheck_2026-11-28.json
Each derived count is asserted against the value reported in the manuscript, so a change in any
input fails loudly instead of silently moving the figure.

Writes paper/insights/figures/fig_audit.{pdf,png}. Run from any directory.
"""

import json
import math
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "paper/latex/figures"))
import _style as S  # noqa: E402, N812

OUT_DIR = ROOT / "paper/insights/figures"

# Documented in results/phase5_part_b_downstream_dossiers.md (hand re-check, 2026-10-05).
WRONG_PMID_EXCLUDED = "1834920"
BROAD_UPGRADES = {"16625614", "10796371", "11279736", "25069726", "29561487", "30383461"}


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    p = k / n
    d = 1 + z**2 / n
    c = (p + z**2 / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / d
    return c - h, c + h


def curated_counts() -> dict:
    df = pd.read_csv(ROOT / "data/interim/tier1_candidates_final3_verified.csv", dtype=str)
    n = df["pmid"].nunique()
    gap = df[(df["pubmed_retracted_tag_confirmed"].str.lower() == "false") & df["pubmed_lookup_error"].isna()]
    k = gap["pmid"].nunique()
    diag = json.loads((ROOT / "results/phase5_27_gap_case_diagnosis_v2.json").read_text(encoding="utf-8"))
    indep = sum(1 for x in diag if x["classification"] == "independent_evidence")
    assert (n, k, indep) == (296, 24, 10), (n, k, indep)
    return {"n": n, "gap": k, "strict": indep}


def random_counts() -> dict:
    res = json.loads((ROOT / "results/phase5_part_b_scaled_check_v2.json").read_text(encoding="utf-8"))["results"]
    resolved = [x for x in res if not x["classification"].startswith("unresolved")]
    resolved = [x for x in resolved if x["pmid"] != WRONG_PMID_EXCLUDED]
    gaps = [x for x in resolved if x["is_gap"]]
    strict = sum(1 for x in gaps if x["classification"] == "gap_independent_evidence")
    broad = strict + sum(1 for x in gaps if x["pmid"] in BROAD_UPGRADES)
    out = {"n": len(resolved), "gap": len(gaps), "strict": strict, "broad": broad}
    assert out == {"n": 298, "gap": 16, "strict": 5, "broad": 11}, out
    return out


def recheck_counts() -> tuple[int, int]:
    s = json.loads((ROOT / "results/pubmed_untagged_recheck_2026-11-28.json").read_text(encoding="utf-8"))["summary"]
    assert (s["n_now_tagged"], s["n_previously_untagged"]) == (0, 24), s
    return s["n_now_tagged"], s["n_previously_untagged"]


def main() -> None:
    S.set_rcparams()
    cur, rnd = curated_counts(), random_counts()
    # The re-check (0/24) is reported in the caption; asserted here so the caption cannot drift.
    recheck_counts()

    rows = [
        # (label, k, n, colour, marker)
        ("Curated pool: disagreement", cur["gap"], cur["n"], S.VERMILLION, "o"),
        ("Curated pool: corroborated, strict", cur["strict"], cur["n"], S.INK, "s"),
        ("Random sample: disagreement", rnd["gap"], rnd["n"], S.VERMILLION, "o"),
        ("Random sample: corroborated, strict", rnd["strict"], rnd["n"], S.INK, "s"),
        ("Random sample: corroborated, broad", rnd["broad"], rnd["n"], S.GRAY, "D"),
    ]
    fig, ax = plt.subplots(figsize=(S.FULL_WIDTH, 2.0))
    ys = [5.4, 4.6, 2.8, 2.0, 1.2]
    for (_label, k, n, col, mk), y in zip(rows, ys, strict=True):
        lo, hi = wilson(k, n)
        p = k / n
        ax.plot([lo * 100, hi * 100], [y, y], color=col, lw=1.2)
        ax.plot(p * 100, y, marker=mk, color=col, ms=5, ls="none")
        ax.text(12.6, y, f"{k}/{n} = {p * 100:.1f}% [{lo * 100:.1f}, {hi * 100:.1f}]", va="center", ha="left")
    ax.set_yticks(ys)
    ax.set_yticklabels([r[0] for r in rows])
    ax.set_xlim(0, 12.5)
    ax.set_ylim(0.6, 6.0)
    ax.set_xlabel("Retracted papers (%), with Wilson 95% CI")
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.subplots_adjust(left=0.27, right=0.72, bottom=0.2, top=0.97)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_DIR / "fig_audit.pdf")
    fig.savefig(OUT_DIR / "fig_audit.png", dpi=300)
    plt.close(fig)
    print("wrote", OUT_DIR / "fig_audit.pdf")


if __name__ == "__main__":
    main()
