"""Stage 8: independently recompute E1 gains from a frozen benchmark artifact.

Usage: python tests/stage8_e1_recompute.py <artifact.json> [repo-root]
The artifact is a stage7_benchmark-style output (dict with "rows", or a bare
list) where each row carries "gt_bpm_store" and "bpm" (the production
detect_bpm_detailed dict). E1 is applied post-hoc via bpm_experiment.apply_e1;
exact = |bpm - gt| < 0.51 (i.e. rounds to the same integer BPM).
Prints a JSON summary including a paired-bootstrap 95% CI for the delta.
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "helper"))
import bpm_experiment as e1  # noqa: E402


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(__doc__)
        return 2
    data = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    rows = data["rows"] if isinstance(data, dict) and "rows" in data else data
    pairs = []
    for row in rows:
        gt = row.get("gt_bpm_store")
        det = row.get("bpm")
        if not gt or not isinstance(det, dict):
            continue
        base = det.get("bpm")
        new = e1.apply_e1(det).get("bpm")
        b = 1 if base is not None and abs(float(base) - float(gt)) < 0.51 else 0
        n = 1 if new is not None and abs(float(new) - float(gt)) < 0.51 else 0
        pairs.append((n - b, new != base, b, n))
    total = len(rows)
    scored = len(pairs)
    gained = sum(1 for d, _, _, _ in pairs if d == 1)
    lost = sum(1 for d, _, _, _ in pairs if d == -1)
    swapped = sum(1 for _, sw, _, _ in pairs if sw)
    base_exact = sum(b for _, _, b, _ in pairs)
    e1_exact = sum(n for _, _, _, n in pairs)
    rng = random.Random(20261210)  # seeded: reproducible bootstrap, not crypto
    deltas = [d for d, _, _, _ in pairs]
    boots = sorted(sum(deltas[rng.randrange(scored)] for _ in range(scored))
                   for _ in range(2000)) if scored else [0]
    summary = {
        "artifact_rows": total, "scored": scored,
        "base_exact": base_exact, "e1_exact": e1_exact,
        "base_pct_of_artifact_rows": round(100 * base_exact / total, 2) if total else None,
        "e1_pct_of_artifact_rows": round(100 * e1_exact / total, 2) if total else None,
        "swapped": swapped, "gained": gained, "lost": lost,
        "bootstrap95_delta_count": [boots[int(0.025 * len(boots))], boots[int(0.975 * len(boots)) - 1]],
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
