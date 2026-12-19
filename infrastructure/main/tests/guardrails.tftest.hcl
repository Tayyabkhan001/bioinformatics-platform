# Fails the build if a change removes a cost or security limit.
# Every provider is mocked, so these tests need no AWS account and create nothing.
mock_provider "aws" {
  override_data {
    target = data.aws_caller_identity.current
    values = { account_id = "000000000000" }
  }
  override_data {
    target = data.aws_subnets.public
    values = { ids = ["subnet-a", "subnet-b", "subnet-c"] }
  }
}
mock_provider "archive" {}
mock_provider "random" {}

variables {
  image_tag = "test"
}

run "cost_limits" {
  command = plan

  assert {
    condition     = aws_batch_compute_environment.fargate.compute_resources[0].max_vcpus <= 2
    error_message = "Batch must stay at 2 vCPUs or fewer."
  }
  assert {
    condition     = aws_batch_compute_environment.fargate.compute_resources[0].type == "FARGATE"
    error_message = "Batch must use Fargate, so nothing runs when there are no jobs."
  }
  assert {
    condition     = alltrue([for d in aws_batch_job_definition.analysis : d.timeout[0].attempt_duration_seconds <= 600])
    error_message = "Every job must stop within 10 minutes."
  }
  assert {
    condition     = aws_dynamodb_table.jobs.billing_mode == "PAY_PER_REQUEST"
    error_message = "DynamoDB must use on-demand billing."
  }
  assert {
    condition     = alltrue([for b in aws_s3_bucket_lifecycle_configuration.data : b.rule[0].expiration[0].days <= 7])
    error_message = "Uploads and results must be deleted within 7 days."
  }
}

run "abuse_limits" {
  command = plan

  assert {
    condition     = aws_apigatewayv2_stage.default.default_route_settings[0].throttling_rate_limit <= 10
    error_message = "The API must stay throttled at 10 requests per second or fewer."
  }
  assert {
    condition     = !contains(aws_apigatewayv2_api.main.cors_configuration[0].allow_origins, "*")
    error_message = "Only known websites may call the API from a browser."
  }
  assert {
    condition     = var.max_upload_mb <= 10 && var.daily_job_limit <= 100
    error_message = "Uploads are limited to 10 MB and 100 jobs a day."
  }
}

run "access_limits" {
  command = plan

  assert {
    condition = length(aws_s3_bucket_public_access_block.this) == length(aws_s3_bucket.this) && alltrue([
      for b in aws_s3_bucket_public_access_block.this :
      b.block_public_acls && b.block_public_policy && b.ignore_public_acls && b.restrict_public_buckets
    ])
    error_message = "Every bucket must block public access."
  }
  assert {
    condition     = alltrue([for r in aws_iam_role.app : endswith(r.permissions_boundary, "policy/bioplatform-boundary")])
    error_message = "Every application role must carry the permissions boundary."
  }
  assert {
    condition = alltrue(flatten([
      for statements in local.role_permissions : [for s in statements : [for a in s.actions : !strcontains(a, "*")]]
    ]))
    error_message = "Application roles must list exact actions, without wildcards."
  }
}
