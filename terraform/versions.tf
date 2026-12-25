terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }
}

# Credentials come from AWS_PROFILE, so no account details are in the code.
provider "aws" {
  region = var.region

  default_tags {
    tags = { Project = var.name }
  }
}
