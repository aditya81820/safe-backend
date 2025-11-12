from pydantic_settings import BaseSettings
from pydantic import BaseModel


class Settings(BaseSettings):
    DATABASE_URL: str
    LOCAL: bool
    AWS_REGION: str
    AWS_ACCESS_KEY_ID: str
    AWS_SECRET_ACCESS_KEY: str
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str 
    MONITOR_BACKEND_URL: str
    S3_BUCKET_NAME: str
    
    MAIL_USERNAME: str
    MAIL_PASSWORD: str
    MAIL_FROM: str
    MAIL_FROM_NAME: str

    # API configuration
    API_KEY: str
    
    class Config:
        case_sensitive = True  


class AWSSettings(BaseModel):
    aws_region: str
    aws_access_key_id: str
    aws_secret_access_key: str


settings = Settings()
