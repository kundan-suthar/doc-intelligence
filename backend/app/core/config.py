from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, gt=0)
    S3_REGION:str
    S3_ACCESS_KEY:str
    S3_SECRET_KEY:str
    S3_BUCKET_NAME:str
    MAX_UPLOAD_SIZE_MB:int

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()