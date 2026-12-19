output "site_url" {
  value = var.enable_cloudfront ? "https://${aws_cloudfront_distribution.site[0].domain_name}" : var.extra_web_origins[0]
}

output "api_url" {
  value = aws_apigatewayv2_api.main.api_endpoint
}

output "site_bucket" {
  value = aws_s3_bucket.this["site"].id
}

output "distribution_id" {
  value = var.enable_cloudfront ? aws_cloudfront_distribution.site[0].id : ""
}
