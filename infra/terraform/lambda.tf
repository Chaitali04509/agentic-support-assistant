data "archive_file" "ticket_webhook" {
  type        = "zip"
  source_file = "${path.module}/../../lambda/ticket_webhook/handler.py"
  output_path = "${path.module}/build/ticket_webhook.zip"
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "ticket_webhook" {
  name               = "${local.name}-ticket-webhook"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "ticket_webhook_logs" {
  role       = aws_iam_role.ticket_webhook.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_lambda_function" "ticket_webhook" {
  function_name    = "${local.name}-ticket-webhook"
  role             = aws_iam_role.ticket_webhook.arn
  runtime          = "python3.12"
  handler          = "handler.handler"
  filename         = data.archive_file.ticket_webhook.output_path
  source_code_hash = data.archive_file.ticket_webhook.output_base64sha256
  timeout          = 15

  environment {
    variables = {
      # Through CloudFront, which is the only path the ALB accepts.
      BACKEND_URL    = "https://${aws_cloudfront_distribution.main.domain_name}"
      WEBHOOK_SECRET = random_password.webhook.result
    }
  }

  depends_on = [aws_cloudwatch_log_group.ticket_webhook]
}

# --- API Gateway (HTTP API) ----------------------------------------------------

resource "aws_apigatewayv2_api" "webhook" {
  name          = "${local.name}-webhook"
  protocol_type = "HTTP"
}

resource "aws_apigatewayv2_integration" "ticket_webhook" {
  api_id                 = aws_apigatewayv2_api.webhook.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.ticket_webhook.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "ticket_webhook" {
  api_id    = aws_apigatewayv2_api.webhook.id
  route_key = "POST /webhook/ticket"
  target    = "integrations/${aws_apigatewayv2_integration.ticket_webhook.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.webhook.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_burst_limit = 20
    throttling_rate_limit  = 10
  }

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_gateway.arn
    format = jsonencode({
      requestId = "$context.requestId"
      ip        = "$context.identity.sourceIp"
      route     = "$context.routeKey"
      status    = "$context.status"
      latency   = "$context.responseLatency"
    })
  }
}

resource "aws_lambda_permission" "api_gateway" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.ticket_webhook.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.webhook.execution_arn}/*/*"
}
