"""Report file storage with signed links valid 300 seconds.

The paper stores reports in S3 under reports/{userId}/{jobId}.{ext} with signed GET URLs.
STORAGE=disk (default) writes to STORAGE_DIR and signs links with HMAC, served by GET /api/v1/files/...
STORAGE=s3 uploads to S3_BUCKET and returns a real presigned URL (for EC2).
"""
import hashlib
import hmac
import os
import time

from app.config import settings

_SECRET = settings.jwt_secret.encode()


def _sig(key: str, exp: int) -> str:
    return hmac.new(_SECRET, f"{key}:{exp}".encode(), hashlib.sha256).hexdigest()[:40]


class DiskStorage:
    def put(self, key: str, data: bytes, content_type: str):
        path = os.path.join(settings.storage_dir, key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def signed_url(self, key: str) -> str:
        exp = int(time.time()) + settings.signed_url_ttl
        return f"{settings.public_base_url}/api/v1/files/{key}?exp={exp}&sig={_sig(key, exp)}"

    def verify(self, key: str, exp: int, sig: str) -> bool:
        return exp >= time.time() and hmac.compare_digest(_sig(key, exp), sig)

    def path(self, key: str) -> str:
        return os.path.join(settings.storage_dir, key)


class S3Storage:
    def __init__(self):
        import boto3
        self.s3 = boto3.client("s3")

    def put(self, key: str, data: bytes, content_type: str):
        self.s3.put_object(Bucket=settings.s3_bucket, Key=key, Body=data, ContentType=content_type)

    def signed_url(self, key: str) -> str:
        return self.s3.generate_presigned_url("get_object", Params={"Bucket": settings.s3_bucket, "Key": key},
                                              ExpiresIn=settings.signed_url_ttl)


def storage():
    return S3Storage() if settings.storage == "s3" else DiskStorage()
