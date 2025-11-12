# CloudWatch Log Group for Lambda

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${var.lambda_function_name}"
  retention_in_days = 14
  tags = {
    Name = "lambda-log-group-safe"
  }
}


# CloudWatch Log Group for API Gateway
resource "aws_cloudwatch_log_group" "apigateway" {
  name              = "/aws/apigateway/${var.api_gateway_name}"
  retention_in_days = 14
  tags = {
    Name = "apigateway-log-group-safe"
  }
}

# CloudWatch Log Group for RDS
resource "aws_cloudwatch_log_group" "rds" {
  name              = "/aws/rds/safe-fast-api"
  retention_in_days = 14
  tags = {
    Name = "rds-log-group-safe"
  }
}



