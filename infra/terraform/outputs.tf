output "app_url" {
  description = "Frontend + API (CloudFront)"
  value       = "https://${aws_cloudfront_distribution.main.domain_name}"
}

output "webhook_url" {
  description = "POST inbound tickets here"
  value       = "${aws_apigatewayv2_api.webhook.api_endpoint}/webhook/ticket"
}

# Values for the GitHub repository variables used by the deploy workflow.
output "github_variables" {
  value = {
    AWS_REGION                 = var.aws_region
    AWS_DEPLOY_ROLE_ARN        = aws_iam_role.github_deploy.arn
    ECR_REPOSITORY             = aws_ecr_repository.backend.name
    ECS_CLUSTER                = aws_ecs_cluster.main.name
    ECS_SERVICE                = aws_ecs_service.backend.name
    ECS_TASK_FAMILY            = aws_ecs_task_definition.backend.family
    FRONTEND_BUCKET            = aws_s3_bucket.frontend.bucket
    CLOUDFRONT_DISTRIBUTION_ID = aws_cloudfront_distribution.main.id
  }
}
