# Reference existing IAM role
data "aws_iam_role" "lambda_exec" {
  name = "lambda-exec-role" # Change to your actual role name if different
}

# Reference existing Security Group
data "aws_security_group" "lambda" {
  filter {
    name   = "group-name"
    values = ["lambda-sg"] # Change to your actual security group name if different
  }
  vpc_id = data.aws_vpc.main.id
}

# Lambda Function
resource "aws_lambda_function" "main" {
  function_name = var.lambda_function_name
  role          = data.aws_iam_role.lambda_exec.arn
  package_type  = "Image"
  image_uri     = var.lambda_image_uri
  architectures = [ "arm64" ]
  
  vpc_config {
    subnet_ids         = [data.aws_subnet.private_a.id]
    security_group_ids = [data.aws_security_group.lambda.id]
  }

  environment {
    variables = var.lambda_env_vars
  }

  timeout     = 120
  memory_size = 2048

  tags = {
    Name = var.lambda_function_name
  }
}

# Variables for Lambda configuration
variable "lambda_function_name" {
  description = "Name of the Lambda function"
  type        = string
}

variable "lambda_image_uri" {
  description = "Path to the Lambda deployment package zip file"
  type        = string
}

variable "lambda_env_vars" {
  description = "Environment variables for Lambda function"
  type        = map(string)
  default     = {}
}
