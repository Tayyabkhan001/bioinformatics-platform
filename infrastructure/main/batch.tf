# Jobs run in two of the account's existing public subnets, so no NAT Gateway is needed.
data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "public" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
  filter {
    name   = "default-for-az"
    values = ["true"]
  }
}

resource "aws_security_group" "batch" {
  name        = "${var.project}-batch"
  description = "Analysis jobs: HTTPS out only, nothing in"
  vpc_id      = data.aws_vpc.default.id
  egress {
    description = "HTTPS to AWS services"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_batch_compute_environment" "fargate" {
  name  = "${var.project}-fargate"
  type  = "MANAGED"
  state = "ENABLED"
  compute_resources {
    type               = "FARGATE"
    max_vcpus          = var.max_vcpus
    subnets            = slice(sort(data.aws_subnets.public.ids), 0, 2)
    security_group_ids = [aws_security_group.batch.id]
  }
}

resource "aws_batch_job_queue" "main" {
  name     = "${var.project}-queue"
  state    = "ENABLED"
  priority = 1
  compute_environment_order {
    order               = 1
    compute_environment = aws_batch_compute_environment.fargate.arn
  }
}

resource "aws_cloudwatch_log_group" "batch" {
  name              = "/${var.project}/batch"
  retention_in_days = var.retention_days
}

resource "aws_batch_job_definition" "analysis" {
  for_each              = local.analyses
  name                  = "${var.project}-${each.key}"
  type                  = "container"
  platform_capabilities = ["FARGATE"]
  timeout { attempt_duration_seconds = var.job_timeout_seconds }
  retry_strategy { attempts = 1 }
  container_properties = jsonencode({
    image            = "${aws_ecr_repository.analysis[each.key].repository_url}:${var.image_tag}"
    executionRoleArn = aws_iam_role.app["batch-execution"].arn
    jobRoleArn       = aws_iam_role.app["batch-job"].arn
    resourceRequirements = [
      { type = "VCPU", value = "1" },
      { type = "MEMORY", value = "2048" },
    ]
    networkConfiguration = { assignPublicIp = "ENABLED" }
    environment = [
      { name = "AWS_DEFAULT_REGION", value = var.region },
      { name = "RESULTS_BUCKET", value = aws_s3_bucket.this["results"].id },
      { name = "UPLOADS_BUCKET", value = aws_s3_bucket.this["uploads"].id },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = aws_cloudwatch_log_group.batch.name
        "awslogs-region"        = var.region
        "awslogs-stream-prefix" = each.key
      }
    }
  })
}
