# Database configuration
# Use the monitor-db endpoint for the existing RDS instance
db_name = "safe_db"
# Database configuration
db_username = "postgres"
db_password = "password"
# Infrastructure settings
aws_region = "us-east-1"


ecr_repository_name = "safe-bytemask-backend-ecr"

#lambda Function
lambda_function_name = "safe-backend"
lambda_image_uri = "871758824323.dkr.ecr.us-east-1.amazonaws.com/safe-bytemask-backend-ecr:latest"
lambda_env_vars = {
  "db_name" = "safe_db"
  "db_username" = "postgres"
  "db_password" = "password"
  "aws_region" = "us-east-1"
  "LOCAL" = "false"
  DATABASE_URL = "postgresql+asyncpg://postgres:password@monitor-db.cfq5brtglkd3.us-east-1.rds.amazonaws.com/safe_db"
  JWT_SECRET_KEY = "a691fc3622f7362608f7a28310605506f354da3d049237ed47d305d57f7946c9"
  JWT_ALGORITHM = "HS256"
  API_KEY = "f854ca62de3b3c3ad7dd6be19b307d871ecc5f17e40e8123ecc1786f5957c099"
  MONITOR_BACKEND_URL="https://api-monitor.bytemasks.com" 
  S3_BUCKET_NAME="bytemasks-bucket-data"
  MAIL_USERNAME = "admin@bytemasks.com"
  MAIL_PASSWORD = "qmdd bkpi spcf eqkk"  
  MAIL_FROM = "admin@bytemasks.com"
  MAIL_FROM_NAME="ByteMasks Labs"

}

api_gateway_name = "safe-api-gateway"
api_gateway_stage = "prod"