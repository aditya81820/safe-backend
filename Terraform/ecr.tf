resource "aws_ecr_repository" "app" {
  name                 = var.ecr_repository_name
  image_tag_mutability = "MUTABLE"
  
  image_scanning_configuration {
    scan_on_push = true
  }
  
  tags = {
    Name        = var.ecr_repository_name
    Environment = "production"
    CreatedBy   = "bytemasks"
    Project     = "safe"
  }
}

# ECR Repository Variable
variable "ecr_repository_name" {
  description = "Name of the ECR repository"
  type        = string
  default     = "safe-bytemask-backend-ecr"
}

