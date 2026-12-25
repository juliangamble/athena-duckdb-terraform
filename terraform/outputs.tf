output "region" {
  value = var.region
}

output "workgroups" {
  value = { for k, w in aws_athena_workgroup.engine : k => w.name }
}

output "database" {
  value = aws_glue_catalog_database.tpch.name
}

output "bucket" {
  value = aws_s3_bucket.data.id
}
