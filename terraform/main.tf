locals {
  engines = {
    duckdb = "DuckDB"
    v3     = "Athena engine version 3"
  }
}

resource "aws_athena_workgroup" "engine" {
  for_each = local.engines

  name          = "${var.name}-${each.key}"
  force_destroy = true

  configuration {
    # Off, so the test script can set a DPU range on each query. The provider
    # has no setting for DPU limits, so a DuckDB query run by hand has no cap.
    enforce_workgroup_configuration = false

    # Engine version 3 bills by data scanned, so this caps a query at about $1.
    # DuckDB workgroups accept this setting but ignore it, so it's left unset.
    bytes_scanned_cutoff_per_query = each.key == "v3" ? 200 * pow(1024, 3) : null

    engine_version {
      selected_engine_version = each.value
    }

    # Athena keeps query results for 24 hours, so no results bucket is needed.
    managed_query_results_configuration {
      enabled = true
    }
  }
}

# Holds the Parquet copy of the test data.
resource "aws_s3_bucket" "data" {
  bucket_prefix = "${var.name}-"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "data" {
  bucket                  = aws_s3_bucket.data.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Safety net: delete the data after a week, even if terraform destroy is forgotten.
resource "aws_s3_bucket_lifecycle_configuration" "data" {
  bucket = aws_s3_bucket.data.id

  rule {
    id     = "expire-test-data"
    status = "Enabled"

    filter {}

    expiration {
      days = 7
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

resource "aws_glue_catalog_database" "tpch" {
  name = replace(var.name, "-", "_")
}

# Covers the whole account, so other spending counts towards it too.
resource "aws_budgets_budget" "test" {
  name         = var.name
  budget_type  = "COST"
  limit_amount = tostring(var.budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = [25, 50, 100]
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [var.alert_email]
    }
  }
}
