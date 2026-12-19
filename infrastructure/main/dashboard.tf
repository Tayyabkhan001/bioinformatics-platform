locals {
  lambda_metric = { for m in ["Errors", "Duration", "Throttles"] : m => [
    for name in local.function_names : ["AWS/Lambda", m, "FunctionName", "${var.project}-${name}"]
  ] }
  widgets = [
    { title = "Jobs", stat = "Sum", metrics = [for m in ["JobsSubmitted", "JobsSucceeded", "JobsFailed"] : [var.project, m]] },
    { title = "Analysis time (seconds)", stat = "Average", metrics = [[var.project, "JobDuration"]] },
    { title = "API requests and errors", stat = "Sum", metrics = [for m in ["Count", "4xx", "5xx"] : ["AWS/ApiGateway", m, "ApiId", aws_apigatewayv2_api.main.id]] },
    { title = "Lambda errors", stat = "Sum", metrics = local.lambda_metric["Errors"] },
    { title = "Lambda duration, p95 (ms)", stat = "p95", metrics = local.lambda_metric["Duration"] },
    { title = "Lambda throttles", stat = "Sum", metrics = local.lambda_metric["Throttles"] },
  ]
}

resource "aws_cloudwatch_dashboard" "main" {
  dashboard_name = var.project
  dashboard_body = jsonencode({
    widgets = [for i, w in local.widgets : {
      type   = "metric"
      x      = (i % 2) * 12
      y      = floor(i / 2) * 6
      width  = 12
      height = 6
      properties = {
        title   = w.title
        region  = var.region
        stat    = w.stat
        period  = 300
        view    = "timeSeries"
        metrics = w.metrics
      }
    }]
  })
}
