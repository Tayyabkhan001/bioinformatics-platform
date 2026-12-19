output "site_url" {
  value = "https://${aws_cloudfront_distribution.site.domain_name}"
}

output "api_url" {
  value = aws_apigatewayv2_api.main.api_endpoint
}

output "site_bucket" {
  value = aws_s3_bucket.this["site"].id
}

output "distribution_id" {
  value = aws_cloudfront_distribution.site.id
}
