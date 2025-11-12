# Infrastructure Deployment Guide for Safe Backend

This document describes the architecture and deployment steps for the Safe Backend infrastructure using Terraform on AWS.

## Architecture Overview

The infrastructure consists of the following AWS resources:

- **VPC & Subnets**: Uses existing VPC and subnets (public and private) referenced by name.
- **RDS (PostgreSQL)**: Managed PostgreSQL instance in private subnets, with a custom parameter group and subnet group.
- **ECR**: Elastic Container Registry for storing Lambda container images.
- **Lambda**: Main backend logic runs as a Lambda function, deployed from a container image in ECR, with environment variables for DB and secrets.
- **API Gateway**: REST API Gateway configured as a proxy to the Lambda function.
- **IAM Roles & Policies**: Lambda execution role and policy attachments for permissions.
- **CloudWatch**: Log groups for Lambda, API Gateway, and RDS for monitoring and logging.

## Prerequisites

- AWS CLI configured with sufficient permissions.
- Terraform >= 1.0 installed.
- Existing VPC, subnets, and security groups (names must match those referenced in the Terraform files).
- Existing IAM roles for Lambda execution and custom policies.
- Docker (for building Lambda image).

## Deployment Steps

1. **Clone the Repository**
   ```powershell
   git clone <repo-url>
   cd safe-backend/Terraform
   ```

2. **Configure Variables**
   - Edit `terraform.tfvars` to set DB credentials, region, Lambda image URI, and environment variables.
   - Ensure referenced VPC, subnets, and security groups exist in your AWS account.

3. **Build and Push Lambda Image**
   - Build the Docker image for Lambda:
     ```powershell
     docker build -t safe-bytemask-backend-ecr:latest ..
     ```
   - Authenticate Docker to ECR:
     ```powershell
     aws ecr get-login-password --region <region> | docker login --username AWS --password-stdin <account-id>.dkr.ecr.<region>.amazonaws.com
     ```
   - Push the image:
     ```powershell
     docker tag safe-bytemask-backend-ecr:latest <account-id>.dkr.ecr.<region>.amazonaws.com/safe-bytemask-backend-ecr:latest
     docker push <account-id>.dkr.ecr.<region>.amazonaws.com/safe-bytemask-backend-ecr:latest
     ```

4. **Initialize Terraform**
   ```powershell
   terraform init
   ```

5. **Review the Plan**
   ```powershell
   terraform plan
   ```

6. **Apply the Infrastructure**
   ```powershell
   terraform apply
   ```
   - Review and confirm the changes.

7. **Post-Deployment**
   - Note the API Gateway endpoint and Lambda function name from the Terraform output.
   - Monitor logs in CloudWatch for Lambda, API Gateway, and RDS.

## Notes
- Ensure all referenced AWS resources (VPC, subnets, security groups, IAM roles) exist and are correctly named.
- Environment variables for Lambda are managed in `terraform.tfvars`.
- For updates, repeat the Docker build/push and `terraform apply` steps.

---

For troubleshooting or further customization, review the individual `.tf` files in the `Terraform/` directory.
