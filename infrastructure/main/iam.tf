# One role per component, each with only the access it needs.
locals {
  uploads_objects = "${aws_s3_bucket.this["uploads"].arn}/uploads/*"
  results_objects = "${aws_s3_bucket.this["results"].arn}/results/*"
  write_logs      = ["logs:CreateLogStream", "logs:PutLogEvents"]

  role_services = {
    api             = "lambda.amazonaws.com"
    dispatcher      = "lambda.amazonaws.com"
    status-updater  = "lambda.amazonaws.com"
    batch-job       = "ecs-tasks.amazonaws.com"
    batch-execution = "ecs-tasks.amazonaws.com"
  }

  role_permissions = {
    api = [
      { actions = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem"], resources = [aws_dynamodb_table.jobs.arn] },
      { actions = ["s3:PutObject"], resources = [local.uploads_objects] },
      { actions = ["s3:GetObject"], resources = [local.results_objects] },
      { actions = local.write_logs, resources = ["${aws_cloudwatch_log_group.lambda["api"].arn}:*"] },
    ]
    dispatcher = [
      { actions = ["dynamodb:UpdateItem"], resources = [aws_dynamodb_table.jobs.arn] },
      {
        actions = ["batch:SubmitJob"]
        resources = concat(
          [aws_batch_job_queue.main.arn],
          flatten([for d in aws_batch_job_definition.analysis : [d.arn_prefix, "${d.arn_prefix}:*"]]),
        )
      },
      { actions = local.write_logs, resources = ["${aws_cloudwatch_log_group.lambda["dispatcher"].arn}:*"] },
    ]
    status-updater = [
      { actions = ["dynamodb:UpdateItem"], resources = [aws_dynamodb_table.jobs.arn] },
      { actions = ["s3:ListBucket"], resources = [aws_s3_bucket.this["results"].arn] },
      { actions = ["s3:GetObject"], resources = [local.results_objects] },
      { actions = local.write_logs, resources = ["${aws_cloudwatch_log_group.lambda["status-updater"].arn}:*"] },
    ]
    batch-job = [
      { actions = ["s3:GetObject"], resources = [local.uploads_objects] },
      { actions = ["s3:PutObject"], resources = [local.results_objects] },
    ]
    batch-execution = [
      { actions = ["ecr:GetAuthorizationToken"], resources = ["*"] },
      {
        actions   = ["ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"]
        resources = [for r in aws_ecr_repository.analysis : r.arn]
      },
      { actions = local.write_logs, resources = ["${aws_cloudwatch_log_group.batch.arn}:*"] },
    ]
  }
}

resource "aws_iam_role" "app" {
  for_each             = local.role_services
  name                 = "${var.project}-app-${each.key}"
  permissions_boundary = local.boundary_arn
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = each.value }
    }]
  })
}

resource "aws_iam_role_policy" "app" {
  for_each = local.role_services
  name     = "access"
  role     = aws_iam_role.app[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [for s in local.role_permissions[each.key] : {
      Effect   = "Allow"
      Action   = s.actions
      Resource = s.resources
    }]
  })
}
