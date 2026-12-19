locals {
  function_names = toset(["api", "dispatcher", "status-updater"])
  functions = {
    api = {
      handler = "api.handler"
      environment = {
        UPLOADS_BUCKET   = aws_s3_bucket.this["uploads"].id
        RESULTS_BUCKET   = aws_s3_bucket.this["results"].id
        MAX_UPLOAD_BYTES = tostring(var.max_upload_mb * 1000000)
        MAX_NCBI_BYTES   = tostring(var.max_ncbi_mb * 1000000)
        DAILY_JOB_LIMIT  = tostring(var.daily_job_limit)
        RETENTION_DAYS   = tostring(var.retention_days)
      }
    }
    dispatcher = {
      handler = "dispatcher.handler"
      environment = {
        JOB_QUEUE             = aws_batch_job_queue.main.arn
        FASTQC_JOB_DEFINITION = aws_batch_job_definition.analysis["fastqc"].arn
        BLAST_JOB_DEFINITION  = aws_batch_job_definition.analysis["blast"].arn
      }
    }
    status-updater = {
      handler     = "status_updater.handler"
      environment = { RESULTS_BUCKET = aws_s3_bucket.this["results"].id }
    }
  }
}

data "archive_file" "lambda" {
  type             = "zip"
  source_dir       = "${path.module}/../../backend/lambda"
  output_path      = "${path.module}/build/lambda.zip"
  excludes         = ["__pycache__"]
  output_file_mode = "0644"
}

resource "aws_cloudwatch_log_group" "lambda" {
  for_each          = local.function_names
  name              = "/${var.project}/lambda/${each.key}"
  retention_in_days = var.retention_days
}

resource "aws_lambda_function" "this" {
  for_each         = local.function_names
  function_name    = "${var.project}-${each.key}"
  role             = aws_iam_role.app[each.key].arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = local.functions[each.key].handler
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256
  memory_size      = 256
  timeout          = 28
  environment {
    variables = merge(local.functions[each.key].environment, {
      JOBS_TABLE       = aws_dynamodb_table.jobs.name
      METRIC_NAMESPACE = var.project
    })
  }
  logging_config {
    log_format = "Text"
    log_group  = aws_cloudwatch_log_group.lambda[each.key].name
  }
  depends_on = [aws_iam_role_policy.app]
}

# New file in the uploads bucket -> dispatcher
resource "aws_lambda_permission" "s3" {
  statement_id   = "AllowUploadsBucket"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.this["dispatcher"].function_name
  principal      = "s3.amazonaws.com"
  source_arn     = aws_s3_bucket.this["uploads"].arn
  source_account = data.aws_caller_identity.current.account_id
}

resource "aws_s3_bucket_notification" "uploads" {
  bucket = aws_s3_bucket.this["uploads"].id
  lambda_function {
    lambda_function_arn = aws_lambda_function.this["dispatcher"].arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "uploads/"
  }
  depends_on = [aws_lambda_permission.s3]
}

# Batch job changes state -> status updater
resource "aws_cloudwatch_event_rule" "batch" {
  name        = "${var.project}-batch-state"
  description = "Save the status of analysis jobs"
  event_pattern = jsonencode({
    source      = ["aws.batch"]
    detail-type = ["Batch Job State Change"]
    detail = {
      status   = ["RUNNING", "SUCCEEDED", "FAILED"]
      jobQueue = [aws_batch_job_queue.main.arn]
    }
  })
}

resource "aws_cloudwatch_event_target" "batch" {
  rule = aws_cloudwatch_event_rule.batch.name
  arn  = aws_lambda_function.this["status-updater"].arn
}

resource "aws_lambda_permission" "events" {
  statement_id  = "AllowEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.this["status-updater"].function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.batch.arn
}
