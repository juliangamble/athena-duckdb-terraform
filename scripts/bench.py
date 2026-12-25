#!/usr/bin/env python3
"""Run the same queries on both engines, and compare time, cost and answers.

  bench.py smoke     one small query on each engine, with DuckDB limited to 4 DPUs
  bench.py full      every query, 3 times, on all three setups
  bench.py report    fetch the real DPU figures and write results/summary.csv
"""
import argparse
import csv
import json
import statistics
import time

import athena

# A query needs a maximum of 8 DPUs or more before it can use several workers.
CONFIGS = {
    "v3": ("v3", None),
    "duckdb-4dpu": ("duckdb", 4),
    "duckdb-nomax": ("duckdb", None),
}
SMOKE = 0  # run number for the trial run, so it stays out of the full results
ANSWERS = athena.ROOT / "results" / "answers"


def same(a, b):
    """Compare answers, allowing for the engines rounding averages differently."""
    if len(a) != len(b):
        return False
    for row_a, row_b in zip(a, b):
        if len(row_a) != len(row_b):
            return False
        for x, y in zip(row_a, row_b):
            if x == y:
                continue
            try:
                x, y = float(x), float(y)
            except (TypeError, ValueError):
                return False
            if abs(x - y) > max(0.0051, 1e-9 * abs(x)):
                return False
    return True


def bench(out, queries, configs, numbers, args):
    ANSWERS.mkdir(parents=True, exist_ok=True)
    for number in numbers:
        for name in queries:
            sql = (athena.ROOT / f"sql/queries/{name}.sql").read_text()
            # Change the order each round, so no setup always goes first.
            order = configs[number % len(configs):] + configs[:number % len(configs)]
            for config in order:
                engine, max_dpu = CONFIGS[config]
                row = athena.run(sql, engine, out, step=name, config=config, number=number,
                                 max_dpu=max_dpu, timeout=args.timeout, max_spend=args.max_spend)
                print(f"{name:6} {config:13} run {number}: {row['state']:9} {row['seconds']:>8}s  "
                      f"{'up to ' if row['cost_is_estimate'] else ''}${float(row['cost_usd']):.5f}  {row['error']}")
                if row["state"] == "SUCCEEDED":
                    answer = athena.result_rows(row["query_id"], out["region"])
                    (ANSWERS / f"{name}.{config}.json").write_text(json.dumps(answer))


def report(out, wait):
    deadline = time.monotonic() + wait
    while (left := athena.refresh(out["region"])) and time.monotonic() < deadline:
        print(f"Waiting for DPU figures on {left} queries...")
        time.sleep(30)

    groups = {}
    runs = [r for r in athena.read_runs() if r["config"] in CONFIGS]
    full = [r for r in runs if int(r["run"]) != SMOKE]
    for r in full or runs:
        groups.setdefault((r["step"], r["config"]), []).append(r)
    summary = []
    for (step, config), runs in sorted(groups.items()):
        ok = [r for r in runs if r["state"] == "SUCCEEDED"]
        times = [float(r["seconds"]) for r in ok]
        base, mine = (ANSWERS / f"{step}.{c}.json" for c in ("v3", config))
        match = ""
        if ok and base.exists() and mine.exists():
            match = "yes" if same(json.loads(base.read_text()), json.loads(mine.read_text())) else "NO"
        summary.append({
            "query": step, "setup": config, "succeeded": f"{len(ok)}/{len(runs)}",
            "median_s": f"{statistics.median(times):.2f}" if ok else "",
            "fastest_s": f"{min(times):.2f}" if ok else "",
            "slowest_s": f"{max(times):.2f}" if ok else "",
            "median_usd": f"{statistics.median(float(r['cost_usd']) for r in ok):.6f}" if ok else "",
            "cost_is_estimate": "yes" if any(r["cost_is_estimate"] == "True" for r in ok) else "no",
            "peak_dpus": max((float(r["dpu_peak"]) for r in ok if r["dpu_peak"]), default=""),
            "scanned_gb": f"{int(ok[-1]['scanned_bytes']) / 1e9:.2f}" if ok else "",
            "same_answer_as_v3": match,
        })
    if not summary:
        print("No test runs recorded yet.")
        return
    with (athena.ROOT / "results/summary.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, summary[0])
        w.writeheader()
        w.writerows(summary)
    for s in summary:
        print("  ".join(f"{k}={v}" for k, v in s.items()))
    if left:
        print(f"{left} costs are still worst-case estimates. Run the report again in a few minutes.")
    print(f"Spent so far, including loading: about ${athena.spent():.2f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["smoke", "full", "report"])
    ap.add_argument("--max-spend", type=float, default=15.0, help="stop before passing this many US dollars")
    ap.add_argument("--timeout", type=int, default=180, help="stop any query after this many seconds")
    ap.add_argument("--repeats", type=int, default=3)
    args = ap.parse_args()
    out = athena.outputs()
    if args.mode == "smoke":
        bench(out, ["small"], ["v3", "duckdb-4dpu"], [SMOKE], args)
    elif args.mode == "full":
        queries = sorted(p.stem for p in (athena.ROOT / "sql/queries").glob("*.sql"))
        bench(out, queries, list(CONFIGS), range(1, args.repeats + 1), args)
    report(out, wait=360)


if __name__ == "__main__":
    main()
