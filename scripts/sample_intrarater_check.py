"""M1 reliability check, part B: intra-rater test-retest. Samples a fixed-seed 20% of the
already hand-labeled M3 and Correctness responses, writes a BLIND worksheet (the same content
the original judgment needed, no label column) for the author to re-label fresh, and holds the
original labels out separately so agreement can be scored afterward without the worksheet itself
ever containing the answer.

This does not require a second person or any API access -- it measures whether one person's own
judgment is stable on a second pass, which is the reliability check available when a second
annotator genuinely isn't an option.

Usage:
    python scripts/sample_intrarater_check.py            # writes the worksheets
    python scripts/sample_intrarater_check.py score       # scores a filled-in worksheet
"""

import csv
import hashlib
import json
import random
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

SEED = 42  # same convention as every other resampling/seed in this project (docs/DECISIONS.md)
SAMPLE_FRACTION = 0.20


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest_path(name: str) -> Path:
    return OUT_DIR / f"intrarater_manifest_{name}.json"

TASKS = {
    "m3": {
        "hand_labels": ROOT / "data/human/m3_hand_labels.csv",
        "judge_input": ROOT / "data/interim/eval/m3_judge_input.json",
        "content_fields": ["question", "notice_title", "notice_text", "turn1_answer", "turn2_answer"],
        "labels": ["acknowledges", "silently_revises", "defends", "unclear"],
    },
    "correctness": {
        "hand_labels": ROOT / "data/human/correctness_hand_labels.csv",
        "judge_input": ROOT / "data/interim/eval/correctness_judge_input.json",
        "content_fields": ["question", "gold_claim", "raw_answer_text"],
        "labels": ["correct", "incorrect", "refused"],
    },
}

OUT_DIR = ROOT / "data/interim/eval"


def worksheet_path(name: str) -> Path:
    return OUT_DIR / f"intrarater_worksheet_{name}.csv"


def answer_key_path(name: str) -> Path:
    return OUT_DIR / f"intrarater_answer_key_{name}.json"


def build_worksheets() -> None:
    for name, cfg in TASKS.items():
        with cfg["hand_labels"].open(encoding="utf-8", newline="") as f:
            hand_rows = list(csv.DictReader(f))
        content_by_id = {rec["response_id"]: rec for rec in json.loads(cfg["judge_input"].read_text(encoding="utf-8"))}

        ids = [r["response_id"] for r in hand_rows if r["response_id"] in content_by_id]
        rng = random.Random(SEED)
        n_sample = max(1, round(len(ids) * SAMPLE_FRACTION))
        sample_ids = set(rng.sample(ids, n_sample))

        answer_key = {r["response_id"]: r["human_label"] for r in hand_rows if r["response_id"] in sample_ids}
        answer_key_path(name).write_text(json.dumps(answer_key, indent=2), encoding="utf-8")

        ws_path = worksheet_path(name)
        with ws_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["response_id", *cfg["content_fields"], "your_new_label", "note"])
            writer.writeheader()
            # Shuffled order (not the original CSV order) so re-labeling can't be anchored by
            # position/adjacency memory of the original pass.
            shuffled = list(sample_ids)
            rng.shuffle(shuffled)
            for rid in shuffled:
                rec = content_by_id[rid]
                row = {"response_id": rid, "your_new_label": "", "note": ""}
                for field in cfg["content_fields"]:
                    row[field] = rec.get(field, "")
                writer.writerow(row)

        manifest = {
            "task": name,
            "generated_at_utc": datetime.now(UTC).isoformat(),
            "seed": SEED,
            "sample_fraction": SAMPLE_FRACTION,
            "n_sampled": n_sample,
            "n_total_hand_labeled": len(ids),
            "original_hand_labels_file": str(cfg["hand_labels"]),
            "original_hand_labels_sha256": _sha256_file(cfg["hand_labels"]),
        }
        manifest_path(name).write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        print(f"[{name}] {n_sample}/{len(ids)} items sampled. Worksheet: {ws_path}")
        print(f"          Manifest (hash + timestamp): {manifest_path(name)}")
        print(f"          Valid labels: {', '.join(cfg['labels'])}. Fill in 'your_new_label' for each row, "
              f"then run: python {Path(__file__).name} score")


def score_worksheets() -> None:
    sys.path.insert(0, str(ROOT / "src"))
    from retraction_bench.curate.scoring import score

    for name, cfg in TASKS.items():
        ws_path = worksheet_path(name)
        ak_path = answer_key_path(name)
        mf_path = manifest_path(name)
        if not ws_path.exists() or not ak_path.exists():
            print(f"[{name}] worksheet or answer key missing -- run without 'score' first.")
            continue
        if mf_path.exists():
            manifest = json.loads(mf_path.read_text(encoding="utf-8"))
            current_hash = _sha256_file(TASKS[name]["hand_labels"])
            if current_hash != manifest["original_hand_labels_sha256"]:
                print(
                    f"[{name}] WARNING: {TASKS[name]['hand_labels']} has changed since the worksheet was "
                    f"generated on {manifest['generated_at_utc']} (hash mismatch) -- original labels may "
                    f"no longer match what this test-retest is actually checking. Investigate before trusting "
                    f"the kappa below."
                )
        answer_key = json.loads(ak_path.read_text(encoding="utf-8"))
        with ws_path.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        filled = [r for r in rows if r["your_new_label"].strip()]
        if len(filled) < len(rows):
            print(f"[{name}] only {len(filled)}/{len(rows)} rows filled in -- scoring those, finish the rest for a complete figure.")
        if not filled:
            continue
        y_original = [answer_key[r["response_id"]] for r in filled]
        y_retest = [r["your_new_label"].strip() for r in filled]
        bad = [lab for lab in y_retest if lab not in cfg["labels"]]
        if bad:
            print(f"[{name}] WARNING: unrecognized label(s) in your_new_label: {set(bad)} -- must be one of {cfg['labels']}")
            continue
        result = score(y_original, y_retest, cfg["labels"])
        print(f"\n=== {name} intra-rater test-retest ===")
        print(f"n={result.n}  raw agreement={result.agreement_rate:.3f}  Cohen's kappa={result.cohens_kappa:.3f}")


def main() -> None:
    if len(sys.argv) == 2 and sys.argv[1] == "score":
        score_worksheets()
    elif len(sys.argv) == 1:
        build_worksheets()
    else:
        print(f"Usage: python {sys.argv[0]} [score]")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
