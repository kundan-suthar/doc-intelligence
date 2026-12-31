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
    WORKER_DATABASE_URL:str
    RETRIEVAL_TOP_K: int = Field(default=12, ge=1, le=50)
    RETRIEVAL_RELEVANCE_THRESHOLD: float = Field(default=0.3, ge=-1, le=1)
    WHOLE_DOCUMENT_MAX_TOKENS: int = Field(default=12000, ge=0)
    EMBEDDING_TIMEOUT_SECONDS: float = Field(default=60, gt=0)
    EMBEDDING_CONNECT_TIMEOUT_SECONDS: float = Field(default=5, gt=0)
    EMBEDDING_READ_TIMEOUT_SECONDS: float = Field(default=15, gt=0)
    EMBEDDING_MAX_ATTEMPTS: int = Field(default=3, ge=1, le=5)
    EMBEDDING_CALLS_PER_MINUTE: int = Field(default=600, ge=1)
    OCR_ENABLED: bool = True
    OCR_MAX_PAGES: int = Field(default=50, ge=1)
    OCR_CONNECT_TIMEOUT_SECONDS: float = Field(default=5, gt=0)
    OCR_READ_TIMEOUT_SECONDS: float = Field(default=30, gt=0)
    CONVERSATION_HISTORY_LIMIT: int = Field(default=12, ge=0, le=100)
    PROMPT_TOKEN_BUDGET: int = Field(default=20000, gt=0)
    PROMPT_CHARS_PER_TOKEN: float = Field(default=3.0, gt=0)
    LLM_GENERATION_TIMEOUT_SECONDS: float = Field(default=120, gt=0)
    LLM_CONNECT_TIMEOUT_SECONDS: float = Field(default=5, gt=0)
    LLM_READ_TIMEOUT_SECONDS: float = Field(default=60, gt=0)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()