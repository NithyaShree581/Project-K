"""Local/S3 raw-log storage. This module intentionally has no analysis-result API."""
import logging
import os
import re
from pathlib import Path
from typing import Protocol

from app import config

logger = logging.getLogger("project_k.storage")
FAILURE_ID = re.compile(r"^[0-9a-fA-F-]{36}$")

class LogStorageError(RuntimeError):
    pass

class LogStorage(Protocol):
    def save_log(self, failure_id: str, text: str, suffix: str = ".log", user_id: str | None = None) -> str: ...
    def get_log(self, failure_id: str, user_id: str | None = None) -> str: ...

def _user_segment(user_id: str | None) -> str | None:
    if user_id is None:
        return None
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", user_id):
        raise LogStorageError("Invalid user storage scope.")
    return user_id

class LocalLogStorage:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def save_log(self, failure_id: str, text: str, suffix: str = ".log", user_id: str | None = None) -> str:
        if not FAILURE_ID.fullmatch(failure_id) or suffix not in {".log", ".txt"}:
            raise LogStorageError("Invalid log object identifier.")
        user = _user_segment(user_id)
        root = self.root / "users" / user if user else self.root
        path = root / f"{failure_id}{suffix}"
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            descriptor = os.open(path, flags, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as output:
                output.write(text)
        except FileExistsError:
            raise LogStorageError("A log with this failure ID already exists.") from None
        except OSError as exc:
            logger.warning("Local raw-log write failed error_type=%s", type(exc).__name__)
            raise LogStorageError("Unable to store the raw pipeline log.") from None
        return path.name

    def get_log(self, failure_id: str, user_id: str | None = None) -> str:
        if not FAILURE_ID.fullmatch(failure_id):
            raise LogStorageError("Invalid log identifier.")
        user = _user_segment(user_id)
        root = self.root / "users" / user if user else self.root
        for suffix in (".log", ".txt"):
            path = root / f"{failure_id}{suffix}"
            if path.is_file():
                try:
                    return path.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError) as exc:
                    logger.warning("Local raw-log read failed error_type=%s", type(exc).__name__)
                    raise LogStorageError("Unable to read the raw pipeline log.") from None
        raise FileNotFoundError("Pipeline log not found.")

    def delete_log(self, failure_id: str, suffix: str, user_id: str | None = None) -> None:
        if FAILURE_ID.fullmatch(failure_id) and suffix in {".log", ".txt"}:
            try:
                user = _user_segment(user_id)
                root = self.root / "users" / user if user else self.root
                (root / f"{failure_id}{suffix}").unlink(missing_ok=True)
            except OSError:
                logger.warning("Local raw-log cleanup failed")

class S3LogStorage:
    def __init__(self, bucket: str, region: str, client=None, local_fallback: LocalLogStorage | None = None):
        if not bucket:
            raise LogStorageError("AWS_S3_BUCKET is required when S3 storage is enabled.")
        if not bucket.startswith("project-k"):
            raise LogStorageError("The configured S3 bucket must use the project-k prefix.")
        self.bucket = bucket
        self.local_fallback = local_fallback
        if client is None:
            try:
                import boto3
                client = boto3.client("s3", region_name=region)
            except Exception as exc:
                logger.warning("S3 client unavailable error_type=%s", type(exc).__name__)
                raise LogStorageError("S3 storage is unavailable.") from None
        self.client = client

    @staticmethod
    def _key(failure_id: str, suffix: str = ".log", user_id: str | None = None) -> str:
        if not FAILURE_ID.fullmatch(failure_id) or suffix not in {".log", ".txt"}:
            raise LogStorageError("Invalid log object identifier.")
        user = _user_segment(user_id)
        if user:
            return f"raw-logs/users/{user}/{failure_id}{suffix}"
        return f"raw-logs/{failure_id}{suffix}"

    def save_log(self, failure_id: str, text: str, suffix: str = ".log", user_id: str | None = None) -> str:
        key = self._key(failure_id, suffix, user_id)
        local_name = self.local_fallback.save_log(failure_id, text, suffix, user_id=user_id) if self.local_fallback else None
        try:
            self.client.put_object(Bucket=self.bucket, Key=key, Body=text.encode("utf-8"),
                                   ContentType="text/plain; charset=utf-8",
                                   ServerSideEncryption=config.AWS_S3_SSE)
        except Exception as exc:
            logger.warning("S3 raw-log upload failed error_type=%s", type(exc).__name__)
            if local_name:
                logger.info("Raw log retained in local fallback after S3 failure")
                return local_name
            raise LogStorageError("Unable to store the raw pipeline log in S3.") from None
        if local_name:
            self.local_fallback.delete_log(failure_id, suffix, user_id=user_id)
        return key

    def get_log(self, failure_id: str, user_id: str | None = None) -> str:
        if not FAILURE_ID.fullmatch(failure_id):
            raise LogStorageError("Invalid log identifier.")
        user = _user_segment(user_id)
        for suffix in (".log", ".txt"):
            try:
                response = self.client.get_object(Bucket=self.bucket, Key=self._key(failure_id, suffix, user))
                body = response["Body"]
                try:
                    text = body.read().decode("utf-8")
                    if self.local_fallback:
                        self.local_fallback.delete_log(failure_id, suffix, user_id=user)
                    return text
                finally:
                    body.close()
            except Exception as exc:
                code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
                if code in {"NoSuchKey", "404", "NotFound"}:
                    continue
                logger.warning("S3 raw-log read failed error_type=%s", type(exc).__name__)
                if self.local_fallback:
                    text = self.local_fallback.get_log(failure_id, user_id=user)
                    self.local_fallback.delete_log(failure_id, suffix, user_id=user)
                    return text
                raise LogStorageError("Unable to read the raw pipeline log from S3.") from None
        if self.local_fallback:
            return self.local_fallback.get_log(failure_id, user_id=user)
        raise FileNotFoundError("Pipeline log not found.")

    def cleanup_local_copy(self, failure_id: str) -> None:
        if self.local_fallback:
            for suffix in (".log", ".txt"):
                self.local_fallback.delete_log(failure_id, suffix)

def get_log_storage(local_root: Path) -> LogStorage:
    if config.AWS_STORAGE_ENABLED:
        return S3LogStorage(config.AWS_S3_BUCKET, config.AWS_REGION,
                            local_fallback=LocalLogStorage(local_root))
    return LocalLogStorage(local_root)
