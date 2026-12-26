# Athena's DuckDB engine, tested with Terraform

Sets up two Amazon Athena workgroups, one on the new DuckDB engine and one on engine version 3 (based on Trino). It runs the same queries on both, compares time, cost and answers, then deletes everything.

> **This costs money.** The scripts aim to stop before US$15, but that's an estimate, not a guarantee. The budget alerts only send email, and can be hours late.

> **DuckDB on Athena is in preview.** Set up, tested and torn down on 2026-12-25.

## Results

Run on 2026-12-25 in `us-east-1`: 6 queries, 3 setups, 3 runs each. All 54 runs succeeded, and every setup gave the same answers. Middle result of the three runs:

| Query | Version 3 | DuckDB, up to 4 DPUs | DuckDB, no maximum |
|---|---|---|---|
| Q1 | **3.82 s**, $0.0230 | 5.27 s, **$0.0020** | 4.80 s, $0.0120 |
| Q3 | 4.71 s, $0.0232 | **4.59 s**, **$0.0017** | 5.31 s, $0.0020 |
| Q5 | 6.37 s, $0.0286 | **5.26 s**, **$0.0020** | 7.07 s, $0.0153 |
| Q6 | **2.65 s**, $0.0207 | 3.48 s, **$0.0013** | 4.60 s, $0.0076 |
| Q18 | 7.66 s, $0.0121 | **4.75 s**, **$0.0018** | 7.18 s, $0.0028 |
| Small lookup | 1.53 s, $0.000050 | **0.89 s**, **$0.000039** | 1.23 s, $0.000055 |

- DuckDB with a maximum of 4 DPUs was the cheapest every time, but version 3 was faster on Q1 and Q6.
- Leaving the maximum off mostly cost more without being faster. Q5 used 68 DPUs.
- Loading and testing cost US$1.02 in total.

**What this doesn't show**

- **It doesn't test AWS's claim about queries of 100 GB or more.** The 113 GB of text became 24.8 GB of Parquet, and each larger query only read 2.4 to 5.7 GB on version 3.
- It's three runs, on one day, in one region, on a preview. Your results will vary.
- The data scanned figure looks unreliable for DuckDB with no maximum: Q5 reported 0.03 GB, against 5.73 GB on the other setups.

The fastest and slowest times are in [`results/summary.csv`](results/summary.csv).

## What's here

| Path | What it is |
|---|---|
| `terraform/` | Two workgroups, a private bucket, a Glue database and a budget with email alerts |
| `sql/load/schema.sql` | The 8 tables, for reading |
| `sql/load/tables.json` | The same columns and the expected row counts, used by `load.py` |
| `sql/queries/` | The six queries. The same SQL runs on both engines |
| `scripts/load.py` | Copies the public text files into Parquet, and checks the row counts |
| `scripts/bench.py` | Runs the queries, and compares time, cost and answers |
| `scripts/check_teardown.py` | Checks that nothing is left after `terraform destroy` |
| `iam/policy.json` | The limited access an IAM user needs to run this |

## You need

- Terraform 1.6 or later, Python 3.9 or later, and a recent AWS CLI (2.44.8 works; 2.38.5 hides DuckDB's real cost)
- An AWS account with nothing important in it, and an IAM user or role. **Don't use the root user**
- Permission to manage Athena, Glue, S3 and Budgets, and to create Athena's service role. `iam/policy.json` covers this, if you keep the default name and Region

## Run it

```bash
git clone https://github.com/juliangamble/athena-duckdb-terraform.git
cd athena-duckdb-terraform

export AWS_PROFILE=your-profile
cd terraform
cp example.tfvars terraform.tfvars   # then put your email address in it
terraform init
terraform plan
terraform apply
cd ..

python3 scripts/bench.py --help
python3 scripts/load.py --tables region nation supplier
python3 scripts/bench.py smoke       # one small query on each engine. Check the cost
python3 scripts/load.py              # converts the rest of the 100 GB to Parquet, once
python3 scripts/bench.py full        # everything, 3 times
python3 scripts/bench.py report      # real DPU costs can arrive a few minutes late
```

## Delete it

```bash
terraform -chdir=terraform destroy
python3 scripts/check_teardown.py
```

This took 9 seconds in our run, and also deletes the data and tables that the scripts made. **It deletes Athena's query history too**, so run `bench.py report` first if you want the final costs. If you made an IAM user for this, delete it by hand.

## Good to know

- **No DPU cap on queries run by hand.** The Terraform AWS provider can't set one yet, so the script sets it on each query. A DuckDB query you run yourself could use up to 120 DPUs, about US$0.70 a minute.
- **DuckDB workgroups ignore the data scanned limit.** Only the version 3 workgroup has one here.
- **A query needs a maximum of 8 DPUs or more to use several workers.** That's the difference between the `duckdb-4dpu` and `duckdb-nomax` tests.
- The test data deletes itself after 7 days if you forget.

The queries are based on TPC-H, but these aren't official TPC results and can't be compared with them.

MIT licence.
