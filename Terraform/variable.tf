variable "aws_region" {
  description = "The AWS region where the resources will be created."
  type        = string
  
}

variable "api_gateway_name" {
  description = "Name for the API Gateway"
  type        = string
  default     = "safe-api-gateway"
}

variable "api_gateway_stage" {
  description = "Deployment stage for API Gateway"
  type        = string
  default     = "prod"
}