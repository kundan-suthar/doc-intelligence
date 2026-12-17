import asyncio
import uuid
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from app.core.config import settings

class StorageError(Exception):
    pass

class S3Storage:
    def __init__(self, *, bucket, region, access_key, secret_key, endpoint_url=None):
        self.bucket = bucket
        self._client = boto3.client(
            "s3",
            region_name=region,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            endpoint_url=endpoint_url or None,
            config=Config(retries={"mode": "standard", "total_max_attempts": 4}),
        )

    @staticmethod
    def build_key(user_id: uuid.UUID) -> str:
        return f"documents/{user_id}/{uuid.uuid4()}.pdf"

    async def upload(self, key: str, data: bytes, content_type: str) -> None:
        try:
            await asyncio.to_thread(
                self._client.put_object,
                Bucket=self.bucket, Key=key, Body=data, ContentType=content_type,
            )
        except ClientError as e:
            raise StorageError("Upload failed") from e

    async def delete(self, key: str) -> None:
        try:
            await asyncio.to_thread(
                self._client.delete_object,
                Bucket=self.bucket, Key=key,
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")

            if code in {"NoSuchKey", "NotFound", "404"} or status_code == 404:
                return
            raise StorageError("delete failed") from exc
        

    async def get(self, key: str) -> bytes:
        try:
            def download() -> bytes:
                response = self._client.get_object(
                    Bucket=self.bucket,
                    Key=key,
                )
                return response["Body"].read()

            return await asyncio.to_thread(download)
        except ClientError as e:
            raise StorageError("download failed") from e

    async def get_doc_url(self, key: str) -> str:
            try:
                def generate_url() -> str:
                    return self._client.generate_presigned_url(
                        "get_object",
                        Params={"Bucket": self.bucket, "Key": key},
                        ExpiresIn=3600,
                    )
    
                return await asyncio.to_thread(generate_url)
            except ClientError as e:
                raise StorageError("pre signed url generation failed") from e


s3 = S3Storage(
    bucket=settings.S3_BUCKET_NAME,
    region=settings.S3_REGION,
    access_key=settings.S3_ACCESS_KEY,
    secret_key=settings.S3_SECRET_KEY,
)