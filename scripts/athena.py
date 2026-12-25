"""Shared helpers: call Athena through the AWS CLI, and track what it costs.

Uses only the Python standard library. Credentials come from AWS_PROFILE.
"""
import csv
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "results" / "runs.csv"
FIELDS = ["query_id", "step", "config", "run", "engine", "state", "seconds", "wall_seconds",
          "scanned_bytes", "dpu_peak", "dpu_ms", "cost_usd", "cost_is_estimate", "max_dpu", "error"]

# US East (N. Virginia), checked 2026-12-19.
USD_PER_DPU_HOUR = 0.35
USD_PER_TB = 5.0
V3_MIN_BYTES = 10_000_000
V3_CUTOFF_BYTES = 200 * 1024**3  # matches terraform/main.tf
LARGEST_DPUS = 120               # largest size for one query in us-east-1


class AwsError(Exception):
    pass


def aws(*args, region=None):
    cmd = ["aws", *args, "--output", "json", "--no-cli-pager"]
    if region:
        cmd += ["--region", region]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise AwsError(p.stderr.strip())
    return json.loads(p.stdout) if p.stdout.strip() else {}


def outputs():
    p = subprocess.run(["terraform", f"-chdir={ROOT / 'terraform'}", "output", "-json"],
                       capture_output=True, text=True)
    values = {k: v["value"] for k, v in json.loads(p.stdout or "{}").items()}
    if not values:
        sys.exit("No Terraform outputs. Run terraform apply first.")
    return values


def read_runs():
    if not RUNS.exists():
        return []
    with RUNS.open(newline="") as f:
        return list(csv.DictReader(f))


def write_runs(rows):
    RUNS.parent.mkdir(exist_ok=True)
    tmp = RUNS.with_suffix(".tmp")
    with tmp.open("w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    tmp.replace(RUNS)


def spent():
    return sum(float(r["cost_usd"] or 0) for r in read_runs())


def worst_case(engine, max_dpu, timeout):
    if engine == "v3":
        return V3_CUTOFF_BYTES / 1e12 * USD_PER_TB
    return (max_dpu or LARGEST_DPUS) * timeout / 3600 * USD_PER_DPU_HOUR


def price(row):
    """Return (cost, is_estimate). DuckDB's DPU figures arrive minutes after the query."""
    if row["engine"] == "v3":
        scanned = int(row["scanned_bytes"] or 0)
        if not scanned:
            return 0.0, False
        return max(scanned, V3_MIN_BYTES) / 1e12 * USD_PER_TB, False
    if row["dpu_ms"] not in ("", None):
        return int(row["dpu_ms"]) / 3_600_000 * USD_PER_DPU_HOUR, False
    dpus = float(row["max_dpu"] or LARGEST_DPUS)
    seconds = max(float(row["wall_seconds"] or 0), float(row["seconds"] or 0))
    return dpus * seconds / 3600 * USD_PER_DPU_HOUR, True


def fill(row, execution):
    stats = execution.get("Statistics", {})
    row["state"] = execution["Status"]["State"]
    row["seconds"] = round(stats.get("TotalExecutionTimeInMillis", 0) / 1000, 3)
    row["scanned_bytes"] = stats.get("DataScannedInBytes", 0)
    row["dpu_peak"] = stats.get("DpuCount", "")
    row["dpu_ms"] = stats.get("DpuConsumedInMillis", "")
    row["error"] = execution["Status"].get("StateChangeReason", "")[:300] if row["state"] != "SUCCEEDED" else ""
    cost, estimate = price(row)
    row["cost_usd"], row["cost_is_estimate"] = f"{cost:.6f}", estimate


def get(query_id, region):
    return aws("athena", "get-query-execution", "--query-execution-id", query_id,
               region=region)["QueryExecution"]


def run(sql, engine, out, *, step, config="", number=1, max_dpu=None, timeout=180, max_spend=15.0):
    """Run one statement, wait for it, and record it. Stops it at the timeout."""
    risk = worst_case(engine, max_dpu, timeout)
    if spent() + risk > max_spend:
        sys.exit(f"Stopped before '{step}': spent about ${spent():.2f}, and this could add up to "
                 f"${risk:.2f}, over the ${max_spend:.2f} limit.")

    args = ["athena", "start-query-execution", "--query-string", sql,
            "--work-group", out["workgroups"][engine],
            "--query-execution-context", f"Database={out['database']}"]
    if max_dpu:
        args += ["--engine-configuration", json.dumps({"Classifications": [{
            "Name": "athena-execution-properties",
            "Properties": {"max-dpu-count": str(max_dpu)}}]})]
    query_id = aws(*args, region=out["region"])["QueryExecutionId"]

    row = dict.fromkeys(FIELDS, "")
    row.update(query_id=query_id, step=step, config=config, run=number, engine=engine,
               max_dpu=max_dpu or "")
    started, stopping = time.monotonic(), False
    try:
        while True:
            execution = get(query_id, out["region"])
            if execution["Status"]["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
                break
            if not stopping and time.monotonic() - started > timeout:
                stop(query_id, out["region"])
                stopping = True
            time.sleep(0.5)
    except BaseException:
        stop(query_id, out["region"])
        print(f"Interrupted. Asked Athena to stop query {query_id}.", file=sys.stderr)
        row.update(state="INTERRUPTED", cost_usd=f"{risk:.6f}", cost_is_estimate=True,
                   wall_seconds=round(time.monotonic() - started, 1))
        write_runs(read_runs() + [row])
        raise
    row["wall_seconds"] = round(time.monotonic() - started, 1)
    fill(row, execution)
    if stopping:
        row["error"] = f"Stopped after {timeout} seconds. {row['error']}"
    write_runs(read_runs() + [row])
    return row


def stop(query_id, region):
    try:
        aws("athena", "stop-query-execution", "--query-execution-id", query_id, region=region)
    except AwsError as e:
        print(f"Could not stop {query_id}: {e}", file=sys.stderr)


def result_rows(query_id, region):
    data = aws("athena", "get-query-results", "--query-execution-id", query_id,
               "--max-items", "1000", region=region)
    rows = [[c.get("VarCharValue") for c in r.get("Data", [])] for r in data["ResultSet"]["Rows"]]
    names = [c["Name"] for c in data["ResultSet"]["ResultSetMetadata"]["ColumnInfo"]]
    return rows[1:] if rows and rows[0] == names else rows


def refresh(region):
    """Replace estimated DuckDB costs with Athena's own figures. Returns how many are left."""
    rows = read_runs()
    for row in rows:
        if row["cost_is_estimate"] == "True":
            execution = get(row["query_id"], region)
            if row["engine"] == "v3" or "DpuConsumedInMillis" in execution.get("Statistics", {}):
                note = row["error"]
                fill(row, execution)
                row["error"] = note or row["error"]
    write_runs(rows)
    return sum(r["cost_is_estimate"] in (True, "True") for r in rows)
