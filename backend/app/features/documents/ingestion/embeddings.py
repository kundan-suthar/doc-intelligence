from botocore.config import Config
from langchain_aws import BedrockEmbeddings

from app.core.config import settings

EMBEDDING_DIMENSIONS = 1024

embeddings = BedrockEmbeddings(
    model_id="amazon.titan-embed-text-v2:0",
    region_name="ap-south-1",
    aws_access_key_id=settings.S3_ACCESS_KEY,
    aws_secret_access_key=settings.S3_SECRET_KEY,
    model_kwargs={
        "dimensions": EMBEDDING_DIMENSIONS,
        "normalize": True,
    },
    config=Config(
        connect_timeout=settings.EMBEDDING_CONNECT_TIMEOUT_SECONDS,
        read_timeout=settings.EMBEDDING_READ_TIMEOUT_SECONDS,
        retries={
            "mode": "standard",
            "total_max_attempts": settings.EMBEDDING_MAX_ATTEMPTS,
        },
    ),
)
