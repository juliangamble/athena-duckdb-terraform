#!/usr/bin/env python3
"""Copy AWS's public 100 GB TPC-H text files into Parquet, using engine version 3.

Safe to run again: tables that already have the right number of rows are skipped.
"""
import argparse
import json
import sys

import athena

SOURCE = "s3://redshift-downloads/TPC-H/2.18/100GB"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max-spend", type=float, default=15.0, help="stop before passing this many US dollars")
    ap.add_argument("--tables", nargs="+", metavar="NAME", help="load only these tables")
    args = ap.parse_args()
    out = athena.outputs()
    tables = json.loads((athena.ROOT / "sql/load/tables.json").read_text())
    if unknown := set(args.tables or []) - set(tables):
        sys.exit(f"Unknown tables: {', '.join(sorted(unknown))}")
    tables = {n: t for n, t in tables.items() if not args.tables or n in args.tables}

    def run(sql, step, timeout=1800):
        return athena.run(sql, "v3", out, step=step, config="load", timeout=timeout, max_spend=args.max_spend)

    def count(name):
        row = run(f"select count(*) from {name}", f"count {name}")
        if row["state"] != "SUCCEEDED":
            return None
        return int(athena.result_rows(row["query_id"], out["region"])[0][0])

    for name, table in tables.items():
        if count(name) == table["rows"]:
            print(f"{name}: already loaded")
            continue
        for sql, step in [
            (f"create external table if not exists {name}_text ({table['columns']}) "
             f"row format delimited fields terminated by '|' location '{SOURCE}/{name}/'", f"define {name}_text"),
            (f"create table {name} with (format = 'PARQUET', write_compression = 'ZSTD', "
             f"external_location = 's3://{out['bucket']}/parquet/{name}/') as select * from {name}_text",
             f"convert {name}"),
        ]:
            row = run(sql, step)
            if row["state"] != "SUCCEEDED":
                sys.exit(f"{step} failed: {row['error']}\nIf files were left behind, empty the "
                         f"parquet/{name}/ folder in the test bucket and drop the table before trying again.")
        rows = count(name)
        if rows != table["rows"]:
            sys.exit(f"{name}: expected {table['rows']:,} rows but found {rows}")
        print(f"{name}: {rows:,} rows, converted in {row['seconds']:.0f}s")
    print(f"Spent so far: about ${athena.spent():.2f}")


if __name__ == "__main__":
    main()
