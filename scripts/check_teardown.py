#!/usr/bin/env python3
"""After terraform destroy, check that nothing from this project is left. Read-only."""
import argparse
import sys

import athena


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--name", default="athena-engine-test", help="the Terraform 'name' variable")
    ap.add_argument("--region", default="us-east-1")
    args = ap.parse_args()
    account = athena.aws("sts", "get-caller-identity")["Account"]
    checks = {
        "Athena workgroups": lambda: [w["Name"] for w in athena.aws(
            "athena", "list-work-groups", region=args.region)["WorkGroups"]],
        "Glue databases": lambda: [d["Name"].replace("_", "-") for d in athena.aws(
            "glue", "get-databases", region=args.region)["DatabaseList"]],
        "S3 buckets": lambda: [b["Name"] for b in athena.aws("s3api", "list-buckets")["Buckets"]],
        "Budgets": lambda: [b["BudgetName"] for b in athena.aws(
            "budgets", "describe-budgets", "--account-id", account).get("Budgets", [])],
    }
    problems = 0
    for label, names in checks.items():
        try:
            left = [n for n in names() if n.startswith(args.name)]
        except athena.AwsError as e:
            # A failed check is not proof that the thing has gone.
            print(f"COULD NOT CHECK  {label}: {e}")
            problems += 1
            continue
        print(f"{'STILL THERE' if left else 'gone':15}  {label} {', '.join(left)}")
        problems += len(left)
    print("\nNot checked here:")
    print("- The role AWSServiceRoleForAmazonAthena is free and shared by the whole account. Leave it.")
    print("- CloudWatch keeps old metrics for a while. They can't be deleted.")
    print("- Look at the bill in two days, because charges arrive late.")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
