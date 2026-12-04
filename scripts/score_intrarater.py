"""Score the blind intra-rater test-retest: the author's December 2026 re-labels
(data/human/intrarater_relabels.csv) against the original hand labels for the same responses,
using the answer keys written when the worksheets were generated (2026-10-02).

Before scoring, checks that the original hand-label files are byte-identical to when the
worksheets were drawn (sha256 in the manifests), so the comparison is against the labels the paper
actually uses. Writes results/intrarater_test_retest.{json,md} (refuses to overwrite).
"""

import csv
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from retraction_bench.curate.scoring import score  # noqa: E402

EVAL = ROOT / "data/interim/eval"
RELABELS = ROOT / "data/human/intrarater_relabels.csv"
OUT_JSON = ROOT / "results/intrarater_test_retest.json"
OUT_MD = ROOT / "results/intrarater_test_retest.md"
LABELS = {
    "correctness": ["correct", "incorrect", "refused"],
    "m3": ["acknowledges", "silently_revises", "defends", "unclear"],
}


def main() -> None:
    for p in (OUT_JSON, OUT_MD):
        if p.exists():
            raise SystemExit(f"{p.name} exists -- not overwriting.")
    with RELABELS.open(encoding="utf-8", newline="") as f:
        relabels = list(csv.DictReader(f))

    out = {"relabel_file": "data/human/intrarater_relabels.csv", "tasks": {}}
    lines = ["# Intra-rater test-retest (blind re-labelling by the author)", ""]
    for task, labels in LABELS.items():
        manifest = json.loads((EVAL / f"intrarater_manifest_{task}.json").read_text(encoding="utf-8"))
        # The manifest stores an absolute path from the author's machine; resolve by file name under
        # data/human/ so the check also runs in a fresh clone.
        orig = ROOT / "data/human" / Path(manifest["original_hand_labels_file"].replace("\\", "/")).name
        current = hashlib.sha256(orig.read_bytes()).hexdigest()
        assert current == manifest["original_hand_labels_sha256"], f"{task}: original labels changed since sampling"
        key = json.loads((EVAL / f"intrarater_answer_key_{task}.json").read_text(encoding="utf-8"))
        rows = [r for r in relabels if r["task"] == task]
        assert {r["response_id"] for r in rows} == set(key), task
        y1 = [key[r["response_id"]] for r in rows]
        y2 = [r["your_new_label"] for r in rows]
        res = score(y1, y2, labels)
        # Bootstrap over responses (10,000 resamples, seed 42); resamples with a single observed
        # label give an undefined kappa and are skipped.
        rng = random.Random(42)
        boots = []
        for _ in range(10_000):
            idx = [rng.randrange(len(y1)) for _ in y1]
            k = score([y1[i] for i in idx], [y2[i] for i in idx], labels).cohens_kappa
            if k == k:
                boots.append(k)
        boots.sort()
        k_lo, k_hi = boots[int(0.025 * len(boots))], boots[int(0.975 * len(boots)) - 1]
        disagreements = [
            {"response_id": r["response_id"], "original": key[r["response_id"]], "retest": r["your_new_label"]}
            for r in rows
            if key[r["response_id"]] != r["your_new_label"]
        ]
        out["tasks"][task] = {
            "n": res.n,
            "raw_agreement": res.agreement_rate,
            "cohens_kappa": res.cohens_kappa,
            "kappa_ci95_bootstrap": [k_lo, k_hi],
            "n_valid_bootstrap": len(boots),
            "original_distribution": dict(Counter(y1)),
            "retest_distribution": dict(Counter(y2)),
            "disagreements": disagreements,
            "worksheet_generated_utc": manifest["generated_at_utc"],
            "seed": manifest["seed"],
            "sample_fraction": manifest["sample_fraction"],
            "n_total_hand_labelled": manifest["n_total_hand_labeled"],
        }
        lines += [
            f"## {task}",
            "",
            f"- n = {res.n} of {manifest['n_total_hand_labeled']} hand-labelled responses "
            f"({manifest['sample_fraction']:.0%} random sample, seed {manifest['seed']})",
            f"- Raw agreement: {res.agreement_rate:.3f}",
            f"- Cohen's kappa: {res.cohens_kappa:.3f} (bootstrap 95% CI {k_lo:.2f} to {k_hi:.2f})",
            f"- Original: {dict(Counter(y1))}; re-test: {dict(Counter(y2))}",
            f"- Disagreements: {len(disagreements)}",
            *[f"  - {d['response_id']}: {d['original']} -> {d['retest']}" for d in disagreements],
            "",
        ]
    OUT_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
