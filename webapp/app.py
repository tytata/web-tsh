from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sqlite3
import stat
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import wraps
from pathlib import Path, PurePosixPath
from typing import Any, Iterator
from urllib.error import HTTPError, URLError
from urllib.request import Request as URLRequest, urlopen

import psycopg
from psycopg.rows import dict_row
from flask import (
    Flask,
    abort,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from PIL import Image, UnidentifiedImageError
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from create_enrollment_excel import (
    IMAGE_EXTENSIONS,
    build_output_path,
    collect_response_rows,
    extract_course_id,
    find_header_row,
    find_images,
    find_source_columns,
    is_header,
)

MAX_RESPONSE_BYTES = 25 * 1024 * 1024
MAX_PHOTO_BYTES = 20 * 1024 * 1024
MAX_PHOTO_COUNT = 200
MAX_UPLOAD_BYTES = 500 * 1024 * 1024
MAX_TEMPLATE_LIBRARY_BYTES = 500 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 1000
JOB_TTL_SECONDS = 23 * 60 * 60
JOB_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
TEMPLATE_ID_PATTERN = JOB_ID_PATTERN
ZIP_METADATA_NAMES = {"__MACOSX", ".DS_Store", "Thumbs.db"}
ADMIN_USERNAME = "admin"
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 1024
MAX_LOGIN_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 300
LOGIN_LOCKOUT_SECONDS = 300
DATABASE_ERRORS = (sqlite3.Error, psycopg.Error)


class InputError(ValueError):
    pass


class PostgresConnection:
    def __init__(self, connection: psycopg.Connection):
        self.connection = connection

    def __enter__(self):
        self.connection.__enter__()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return self.connection.__exit__(exc_type, exc_value, traceback)

    def execute(self, query: str, parameters=()):
        return self.connection.execute(query.replace("?", "%s"), parameters)

    def close(self):
        self.connection.close()


class JobStore:
    def __init__(
        self,
        path: Path | str,
        initial_admin_password: str | None,
        *,
        initialize_local_auth: bool = True,
    ):
        self.database_url = (
            str(path)
            if isinstance(path, str)
            and path.startswith(("postgres://", "postgresql://"))
            else None
        )
        self.path = None if self.database_url else Path(path)
        if self.database_url and initialize_local_auth:
            raise RuntimeError(
                "Local accounts cannot be initialized in PostgreSQL mode."
            )
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        else:
            with psycopg.connect(self.database_url) as connection:
                connection.execute("CREATE SCHEMA IF NOT EXISTS converter")

        with self.connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    course_id TEXT NOT NULL,
                    student_count INTEGER NOT NULL,
                    image_count INTEGER NOT NULL,
                    warnings TEXT NOT NULL,
                    output_name TEXT,
                    error_message TEXT,
                    created_at DOUBLE PRECISION NOT NULL,
                    updated_at DOUBLE PRECISION NOT NULL,
                    expires_at DOUBLE PRECISION NOT NULL,
                    deleted INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            if initialize_local_auth:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        username TEXT PRIMARY KEY COLLATE NOCASE,
                        password_hash TEXT NOT NULL,
                        created_at DOUBLE PRECISION NOT NULL,
                        updated_at DOUBLE PRECISION NOT NULL,
                        session_version INTEGER NOT NULL DEFAULT 0
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS login_attempts (
                        throttle_key TEXT PRIMARY KEY,
                        failed_attempts INTEGER NOT NULL,
                        window_started_at DOUBLE PRECISION NOT NULL,
                        locked_until DOUBLE PRECISION
                    )
                    """
                )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS templates (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    created_at DOUBLE PRECISION NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS jobs_owner_created "
                "ON jobs(owner_id, created_at DESC)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at DOUBLE PRECISION NOT NULL
                )
                """
            )
            connection.execute(
                """
                INSERT INTO schema_migrations (version, applied_at)
                VALUES (?, ?)
                ON CONFLICT(version) DO NOTHING
                """,
                (1, time.time()),
            )
            if initialize_local_auth:
                admin_exists = connection.execute(
                    "SELECT 1 FROM users WHERE username = ?",
                    (ADMIN_USERNAME,),
                ).fetchone()
                if admin_exists is None:
                    if not initial_admin_password:
                        raise RuntimeError(
                            "Set ADMIN_INITIAL_PASSWORD to initialize the admin account."
                        )
                    if len(initial_admin_password) < MIN_PASSWORD_LENGTH:
                        raise RuntimeError(
                            f"ADMIN_INITIAL_PASSWORD must contain at least "
                            f"{MIN_PASSWORD_LENGTH} characters."
                        )
                    if len(initial_admin_password) > MAX_PASSWORD_LENGTH:
                        raise RuntimeError(
                            f"ADMIN_INITIAL_PASSWORD must contain no more than "
                            f"{MAX_PASSWORD_LENGTH} characters."
                        )
                    now = time.time()
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO users (
                            username, password_hash, created_at, updated_at
                        ) VALUES (?, ?, ?, ?)
                        """,
                        (
                            ADMIN_USERNAME,
                            generate_password_hash(initial_admin_password),
                            now,
                            now,
                        ),
                    )

    def connect(self):
        if self.database_url:
            connection = psycopg.connect(
                self.database_url,
                row_factory=dict_row,
            )
            connection.execute("SET search_path TO converter, public")
            return PostgresConnection(connection)
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def connection(self) -> Iterator[Any]:
        connection = self.connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    @staticmethod
    def _to_dict(row: Any | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        result["warnings"] = json.loads(result["warnings"])
        result["deleted"] = bool(result["deleted"])
        return result

    def create(
        self,
        job_id: str,
        owner_id: str,
        course_id: str,
        student_count: int,
        image_count: int,
        warnings: list[str],
        now: float,
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO jobs (
                    id, owner_id, status, course_id, student_count,
                    image_count, warnings, created_at, updated_at, expires_at
                ) VALUES (?, ?, 'ready', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    owner_id,
                    course_id,
                    student_count,
                    image_count,
                    json.dumps(warnings),
                    now,
                    now,
                    now + JOB_TTL_SECONDS,
                ),
            )

    def get(self, job_id: str, owner_id: str) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM jobs WHERE id = ? AND owner_id = ? AND deleted = 0",
                (job_id, owner_id),
            ).fetchone()
        return self._to_dict(row)

    def get_for_worker(self, job_id: str) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
        return self._to_dict(row)

    def list_for_owner(self, owner_id: str) -> list[dict[str, Any]]:
        with self.connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM jobs
                WHERE owner_id = ? AND deleted = 0
                ORDER BY created_at DESC
                """,
                (owner_id,),
            ).fetchall()
        return [self._to_dict(row) for row in rows if row is not None]

    def update(
        self,
        job_id: str,
        *,
        status: str | None = None,
        output_name: str | None = None,
        error_message: str | None = None,
    ) -> None:
        assignments = ["updated_at = ?"]
        values: list[Any] = [time.time()]
        if status is not None:
            assignments.append("status = ?")
            values.append(status)
        if output_name is not None:
            assignments.append("output_name = ?")
            values.append(output_name)
        if error_message is not None:
            assignments.append("error_message = ?")
            values.append(error_message)
        values.append(job_id)
        with self.connection() as connection:
            connection.execute(
                f"UPDATE jobs SET {', '.join(assignments)} WHERE id = ?",
                values,
            )

    def mark_deleted(self, job_id: str, owner_id: str) -> str | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT status FROM jobs WHERE id = ? AND owner_id = ? "
                "AND deleted = 0",
                (job_id, owner_id),
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                "UPDATE jobs SET deleted = 1, updated_at = ? WHERE id = ?",
                (time.time(), job_id),
            )
        return str(row["status"])

    def cleanup_candidates(self, now: float) -> list[str]:
        with self.connection() as connection:
            rows = connection.execute(
                """
                SELECT id FROM jobs
                WHERE (deleted = 1 AND status != 'processing')
                   OR expires_at <= ?
                """,
                (now,),
            ).fetchall()
        return [str(row["id"]) for row in rows]

    def queue(self, job_id: str) -> bool:
        with self.connection() as connection:
            cursor = connection.execute(
                """
                UPDATE jobs SET status = 'queued', updated_at = ?
                WHERE id = ? AND status = 'ready' AND deleted = 0
                """,
                (time.time(), job_id),
            )
        return cursor.rowcount == 1

    def remove(self, job_id: str) -> None:
        with self.connection() as connection:
            connection.execute("DELETE FROM jobs WHERE id = ?", (job_id,))

    def add_template(
        self, template_id: str, filename: str, size: int, created_at: float
    ) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO templates (id, filename, size, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (template_id, filename, size, created_at),
            )

    def list_templates(self) -> list[dict[str, Any]]:
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT id, filename, size, created_at FROM templates "
                "ORDER BY created_at DESC, id"
            ).fetchall()
        return [dict(row) for row in rows]

    def get_template(self, template_id: str) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT id, filename, size, created_at FROM templates "
                "WHERE id = ?",
                (template_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def template_storage_size(self) -> int:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT COALESCE(SUM(size), 0) AS total FROM templates"
            ).fetchone()
        return int(row["total"])

    def remove_template(self, template_id: str) -> None:
        with self.connection() as connection:
            connection.execute("DELETE FROM templates WHERE id = ?", (template_id,))

    def get_user(self, username: str) -> Any | None:
        with self.connection() as connection:
            return connection.execute(
                """
                SELECT username, password_hash, session_version
                FROM users WHERE username = ?
                """,
                (username,),
            ).fetchone()

    def login_is_locked(self, throttle_key: str, now: float) -> bool:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT failed_attempts, window_started_at, locked_until "
                "FROM login_attempts WHERE throttle_key = ?",
                (throttle_key,),
            ).fetchone()
            if row is None:
                return False
            if row["locked_until"] is not None and row["locked_until"] > now:
                return True
            if row["window_started_at"] + LOGIN_WINDOW_SECONDS <= now:
                connection.execute(
                    "DELETE FROM login_attempts WHERE throttle_key = ?",
                    (throttle_key,),
                )
            return False

    def record_login_failure(self, throttle_key: str, now: float) -> None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT failed_attempts, window_started_at FROM login_attempts "
                "WHERE throttle_key = ?",
                (throttle_key,),
            ).fetchone()
            if row is None or row["window_started_at"] + LOGIN_WINDOW_SECONDS <= now:
                connection.execute(
                    """
                    INSERT INTO login_attempts (
                        throttle_key, failed_attempts, window_started_at,
                        locked_until
                    ) VALUES (?, 1, ?, NULL)
                    ON CONFLICT(throttle_key) DO UPDATE SET
                        failed_attempts = 1,
                        window_started_at = excluded.window_started_at,
                        locked_until = NULL
                    """,
                    (throttle_key, now),
                )
                return

            attempts = int(row["failed_attempts"]) + 1
            locked_until = (
                now + LOGIN_LOCKOUT_SECONDS
                if attempts >= MAX_LOGIN_ATTEMPTS
                else None
            )
            connection.execute(
                """
                UPDATE login_attempts SET failed_attempts = ?, locked_until = ?
                WHERE throttle_key = ?
                """,
                (attempts, locked_until, throttle_key),
            )

    def clear_login_failures(self, throttle_key: str) -> None:
        with self.connection() as connection:
            connection.execute(
                "DELETE FROM login_attempts WHERE throttle_key = ?",
                (throttle_key,),
            )


def _safe_job_directory(storage_root: Path, job_id: str) -> Path:
    if not JOB_ID_PATTERN.fullmatch(job_id):
        raise InputError("Mã tác vụ không hợp lệ.")
    root = storage_root.resolve()
    directory = (root / job_id).resolve()
    if directory.parent != root:
        raise InputError("Đường dẫn tác vụ không hợp lệ.")
    return directory


def _safe_template_path(storage_root: Path, template_id: str) -> Path:
    if not TEMPLATE_ID_PATTERN.fullmatch(template_id):
        raise InputError("Mã template không hợp lệ.")
    root = storage_root.resolve()
    path = (root / f"{template_id}.xlsx").resolve()
    if path.parent != root:
        raise InputError("Đường dẫn template không hợp lệ.")
    return path


def _uploaded_basename(filename: str) -> str:
    normalized = filename.replace("\\", "/")
    if "\x00" in normalized:
        raise InputError("Tên tệp không hợp lệ.")
    return normalized.rsplit("/", 1)[-1]


def _copy_stream(upload, destination: Path, limit: int) -> int:
    total = 0
    with destination.open("wb") as target:
        while True:
            chunk = upload.stream.read(64 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise InputError("Tệp vượt quá giới hạn dung lượng cho phép.")
            target.write(chunk)
    if total == 0:
        raise InputError("Tệp tải lên đang rỗng.")
    return total


def _validate_xlsx(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ARCHIVE_ENTRIES:
                raise InputError("Workbook chứa quá nhiều thành phần.")
            if "[Content_Types].xml" not in archive.namelist() or (
                "xl/workbook.xml" not in archive.namelist()
            ):
                raise InputError("Tệp không phải workbook Excel .xlsx hợp lệ.")
            if sum(entry.file_size for entry in entries) > MAX_UPLOAD_BYTES:
                raise InputError("Workbook giải nén vượt quá 500 MB.")
            corrupt_entry = archive.testzip()
            if corrupt_entry:
                raise InputError("Workbook Excel bị lỗi hoặc không đọc được.")
            if "xl/vbaProject.bin" in archive.namelist():
                raise InputError("Không hỗ trợ workbook có macro.")
    except (OSError, zipfile.BadZipFile, RuntimeError) as error:
        raise InputError("Không thể đọc workbook Excel đã tải lên.") from error


def _validate_template(path: Path) -> None:
    _validate_xlsx(path)
    workbook = None
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
        if len(workbook.worksheets) != 4:
            raise InputError("Template phải có đúng 4 worksheet.")
    except InputError:
        raise
    except (InvalidFileException, OSError, ValueError, KeyError) as error:
        raise InputError("Không thể đọc workbook template.") from error
    finally:
        if workbook is not None:
            workbook.close()


def _validate_image(path: Path) -> None:
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            if image.width < 1 or image.height < 1:
                raise InputError("Một ảnh có kích thước không hợp lệ.")
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as error:
        raise InputError("Một ảnh tải lên bị lỗi hoặc không được hỗ trợ.") from error


def _safe_photo_name(filename: str) -> str:
    basename = _uploaded_basename(filename)
    if basename in {"", ".", ".."}:
        raise InputError("Tên ảnh không hợp lệ.")
    safe_name = secure_filename(basename)
    if not safe_name or Path(safe_name).suffix.casefold() not in IMAGE_EXTENSIONS:
        raise InputError("Chỉ chấp nhận ảnh JPG, JPEG, PNG, BMP hoặc GIF.")
    return safe_name


def _save_folder_uploads(uploads, image_folder: Path) -> int:
    selected = [upload for upload in uploads if upload and upload.filename]
    if len(selected) > MAX_PHOTO_COUNT:
        raise InputError("Chỉ được tải tối đa 200 ảnh.")
    total = 0
    names: set[str] = set()
    for upload in selected:
        name = _safe_photo_name(upload.filename)
        if name.casefold() in names:
            raise InputError("Thư mục ảnh có tên tệp bị trùng.")
        names.add(name.casefold())
        destination = image_folder / name
        size = _copy_stream(upload, destination, MAX_PHOTO_BYTES)
        total += size
        if total > MAX_UPLOAD_BYTES:
            raise InputError("Tổng dung lượng upload vượt quá 500 MB.")
        _validate_image(destination)
    return len(selected)


def _safe_zip_member(info: zipfile.ZipInfo) -> str | None:
    normalized = info.filename.replace("\\", "/")
    if "\x00" in normalized:
        raise InputError("ZIP chứa tên đường dẫn không hợp lệ.")
    path = PurePosixPath(normalized)
    if path.is_absolute() or any(part in {"..", ""} for part in path.parts):
        raise InputError("ZIP chứa đường dẫn không an toàn.")
    if path.parts and re.match(r"^[A-Za-z]:", path.parts[0]):
        raise InputError("ZIP chứa đường dẫn tuyệt đối không an toàn.")
    mode = info.external_attr >> 16
    if stat.S_ISLNK(mode):
        raise InputError("ZIP không được chứa symbolic link.")
    if info.is_dir():
        return None
    if any(part in ZIP_METADATA_NAMES for part in path.parts):
        return None
    return path.name


def _extract_photo_zip(zip_path: Path, image_folder: Path) -> int:
    try:
        with zipfile.ZipFile(zip_path) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ARCHIVE_ENTRIES:
                raise InputError("ZIP chứa quá nhiều thành phần.")
            expanded_size = sum(entry.file_size for entry in entries)
            if expanded_size > MAX_UPLOAD_BYTES:
                raise InputError("ZIP giải nén vượt quá 500 MB.")
            if archive.testzip():
                raise InputError("ZIP bị lỗi hoặc không đọc được.")

            selected = []
            seen_paths: set[str] = set()
            for info in entries:
                name = _safe_zip_member(info)
                if name is None:
                    continue
                normalized = info.filename.replace("\\", "/").casefold()
                if normalized in seen_paths:
                    raise InputError("ZIP chứa đường dẫn tệp bị trùng.")
                seen_paths.add(normalized)
                if Path(name).suffix.casefold() not in IMAGE_EXTENSIONS:
                    raise InputError("ZIP chỉ được chứa ảnh JPG, JPEG, PNG, BMP hoặc GIF.")
                if info.file_size > MAX_PHOTO_BYTES:
                    raise InputError("Một ảnh trong ZIP vượt quá 20 MB.")
                selected.append((info, name))
            if len(selected) > MAX_PHOTO_COUNT:
                raise InputError("Chỉ được tải tối đa 200 ảnh.")

            names: set[str] = set()
            for info, original_name in selected:
                name = _safe_photo_name(original_name)
                if name.casefold() in names:
                    raise InputError("ZIP có nhiều ảnh trùng tên.")
                names.add(name.casefold())
                destination = image_folder / name
                written = 0
                with archive.open(info) as source, destination.open("wb") as target:
                    while True:
                        chunk = source.read(64 * 1024)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > MAX_PHOTO_BYTES:
                            raise InputError("Một ảnh trong ZIP vượt quá 20 MB.")
                        target.write(chunk)
                if written != info.file_size:
                    raise InputError("Kích thước ảnh trong ZIP không khớp.")
                _validate_image(destination)
            return len(selected)
    except InputError:
        raise
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as error:
        raise InputError("Không thể đọc ZIP ảnh đã tải lên.") from error


def _response_summary(template_path: Path, response_path: Path) -> tuple[str, int]:
    course_id = extract_course_id(response_path)
    template = load_workbook(template_path, data_only=True, read_only=False)
    source = None
    try:
        if len(template.worksheets) != 4:
            raise InputError("Template phải có đúng 4 worksheet.")
        template_sheet = template.worksheets[0]
        header_row = find_header_row(template_sheet)
        target_headers = [
            template_sheet.cell(header_row, column).value
            for column in range(1, template_sheet.max_column + 1)
        ]
        target_headers = [
            header
            for header in target_headers
            if header is not None
            and not is_header(header, "STT")
            and not is_header(header, "Ảnh")
        ]
        source = load_workbook(response_path, data_only=True, read_only=True)
        if not source.worksheets:
            raise InputError("Workbook phản hồi không có worksheet.")
        source_sheet = source.worksheets[0]
        if source_sheet.max_row is None or source_sheet.max_column is None:
            source_sheet.calculate_dimension(force=True)
        source_columns = find_source_columns(source_sheet, target_headers)
        rows = collect_response_rows(source_sheet, source_columns)
        return course_id, len(rows)
    except (KeyError, OSError, ValueError, zipfile.BadZipFile) as error:
        if isinstance(error, InputError):
            raise
        raise InputError(
            "Không thể đọc cấu trúc workbook hoặc thiếu cột phản hồi bắt buộc."
        ) from error
    finally:
        template.close()
        if source is not None:
            source.close()


def _warnings_for_inputs(
    student_count: int, image_numbers: set[int], ignored_image_count: int
) -> list[str]:
    warnings = []
    missing = sorted(set(range(1, student_count + 1)) - image_numbers)
    unused = sorted(image_numbers - set(range(1, student_count + 1)))
    if missing:
        warnings.append("Thiếu ảnh STT: " + ", ".join(map(str, missing)))
    if unused:
        warnings.append("Ảnh không khớp STT: " + ", ".join(map(str, unused)))
    if ignored_image_count:
        warnings.append(
            f"Bỏ qua {ignored_image_count} tệp ảnh không có STT ở đầu tên."
        )
    return warnings


def _safe_generation_error(stderr: str) -> str:
    message = stderr.casefold()
    if "could not find a course identifier" in message:
        return "Tên workbook phản hồi cần có mã khóa học, ví dụ KHOÁ 2.18."
    if "missing a source column" in message:
        return "Workbook phản hồi thiếu một hoặc nhiều cột bắt buộc."
    if "more than one image starts with number" in message:
        return "Có nhiều ảnh cùng số thứ tự; hãy giữ một ảnh cho mỗi STT."
    if "could not read the image" in message:
        return "Một ảnh không đọc được; hãy kiểm tra định dạng và nội dung ảnh."
    return (
        "Không tạo được workbook. Hãy kiểm tra template, cột phản hồi "
        "và số thứ tự ảnh."
    )


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    project_root = Path(__file__).resolve().parents[1]
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("APP_SECRET_KEY"),
        AUTH_MODE=os.environ.get(
            "AUTH_MODE",
            "strapi" if os.environ.get("NODE_ENV") == "production" else "local",
        ),
        STRAPI_AUTH_VERIFY_URL=os.environ.get("STRAPI_AUTH_VERIFY_URL"),
        CONVERTER_SERVICE_TOKEN=os.environ.get("CONVERTER_SERVICE_TOKEN"),
        DATABASE_URL=os.environ.get("DATABASE_URL"),
        ADMIN_INITIAL_PASSWORD=os.environ.get("ADMIN_INITIAL_PASSWORD"),
        STORAGE_ROOT=os.environ.get(
            "STORAGE_ROOT", str(project_root / "local-data")
        ),
        MAX_CONTENT_LENGTH=MAX_UPLOAD_BYTES,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=True,
        PERMANENT_SESSION_LIFETIME=60 * 60,
        JOB_TIMEOUT_SECONDS=30 * 60,
        MAX_CONCURRENT_JOBS=2,
        CLEANUP_INTERVAL_SECONDS=60,
        START_CLEANUP_THREAD=True,
        RUN_JOBS_INLINE=False,
        TRUST_PROXY=False,
    )
    if test_config:
        app.config.update(test_config)
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("APP_SECRET_KEY must be configured.")
    if app.config["AUTH_MODE"] not in {"local", "strapi"}:
        raise RuntimeError("AUTH_MODE must be 'local' or 'strapi'.")
    if app.config["AUTH_MODE"] == "strapi" and (
        not app.config.get("STRAPI_AUTH_VERIFY_URL")
        or not app.config.get("CONVERTER_SERVICE_TOKEN")
    ):
        raise RuntimeError(
            "STRAPI_AUTH_VERIFY_URL and CONVERTER_SERVICE_TOKEN are required "
            "when AUTH_MODE is 'strapi'."
        )
    if (
        app.config["AUTH_MODE"] == "strapi"
        and not app.config.get("DATABASE_URL")
        and not app.config.get("TESTING")
    ):
        raise RuntimeError("DATABASE_URL is required in Strapi authentication mode.")

    storage_root = Path(app.config["STORAGE_ROOT"]).resolve()
    storage_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    jobs_root = storage_root / "jobs"
    jobs_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    templates_root = storage_root / "templates"
    templates_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    store = JobStore(
        app.config.get("DATABASE_URL") or storage_root / "jobs.sqlite3",
        app.config.get("ADMIN_INITIAL_PASSWORD"),
        initialize_local_auth=app.config["AUTH_MODE"] == "local",
    )

    if app.config["TRUST_PROXY"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    app.extensions["job_store"] = store
    app.extensions["job_storage"] = jobs_root
    app.extensions["template_storage"] = templates_root
    app.extensions["template_storage_lock"] = threading.Lock()
    app.extensions["job_executor"] = ThreadPoolExecutor(
        max_workers=int(app.config["MAX_CONCURRENT_JOBS"]),
        thread_name_prefix="workbook-job",
    )
    app.extensions["job_slots"] = threading.BoundedSemaphore(
        int(app.config["MAX_CONCURRENT_JOBS"])
    )

    app.config["DUMMY_PASSWORD_HASH"] = generate_password_hash(
        secrets.token_urlsafe(32)
    )

    def csrf_token() -> str:
        token = session.get("_csrf_token")
        if not token:
            token = secrets.token_urlsafe(32)
            session["_csrf_token"] = token
        return token

    app.jinja_env.globals["csrf_token"] = csrf_token

    def current_user() -> dict[str, str] | None:
        if app.config["AUTH_MODE"] == "strapi":
            if hasattr(g, "converter_user"):
                return g.converter_user

            g.converter_user = None
            authorization = request.headers.get("Authorization", "")
            if not authorization.startswith("Bearer "):
                return None

            verify_request = URLRequest(
                app.config["STRAPI_AUTH_VERIFY_URL"],
                data=b"{}",
                headers={
                    "Authorization": authorization,
                    "Content-Type": "application/json",
                    "X-Converter-Service-Token": app.config[
                        "CONVERTER_SERVICE_TOKEN"
                    ],
                },
                method="POST",
            )
            try:
                with urlopen(verify_request, timeout=5) as response:
                    result = json.loads(response.read())
            except HTTPError as error:
                if error.code in {401, 403}:
                    return None
                app.logger.error(
                    "Strapi authorization returned HTTP %s.", error.code
                )
                g.converter_auth_error = True
                return None
            except (
                URLError,
                TimeoutError,
                UnicodeDecodeError,
                json.JSONDecodeError,
            ) as error:
                app.logger.error("Could not verify access with Strapi: %s", error)
                g.converter_auth_error = True
                return None

            authorized = (
                isinstance(result, dict) and result.get("authorized") is True
            )
            user = result.get("user") if isinstance(result, dict) else None
            if (
                authorized
                and isinstance(user, dict)
                and user.get("roleName") == "admin"
            ):
                user_id = user.get("id")
                if user_id is not None:
                    g.converter_user = {
                        "id": str(user_id),
                        "display": str(user_id),
                    }
                    return g.converter_user

            app.logger.error("Strapi returned an invalid authorization response.")
            g.converter_auth_error = True
            return None

        user_id = session.get("user_id")
        if not isinstance(user_id, str) or not user_id:
            return None
        user = store.get_user(user_id)
        if (
            user is None
            or session.get("auth_version") != user["session_version"]
        ):
            session.clear()
            return None
        return {
            "id": user_id,
            "display": str(session.get("user_display", "User")),
        }

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if current_user() is None:
                if request.path.startswith("/api/"):
                    if getattr(g, "converter_auth_error", False):
                        return jsonify(error="Authorization service unavailable."), 503
                    return jsonify(error="Authentication required."), 401
                return redirect(url_for("index"))
            return view(*args, **kwargs)

        return wrapped

    def job_directory(job_id: str) -> Path:
        return _safe_job_directory(jobs_root, job_id)

    def template_path(template_id: str) -> Path:
        return _safe_template_path(templates_root, template_id)

    def templates_for_view() -> list[dict[str, Any]]:
        templates = []
        for item in store.list_templates():
            templates.append(
                {
                    **item,
                    "size_label": f"{item['size'] / (1024 * 1024):.1f} MB",
                    "uploaded_at": time.strftime(
                        "%d/%m/%Y %H:%M",
                        time.localtime(item["created_at"]),
                    ),
                }
            )
        return templates

    def cleanup_expired_jobs() -> None:
        now = time.time()
        for job_id in store.cleanup_candidates(now):
            directory = job_directory(job_id)
            try:
                if directory.exists():
                    shutil.rmtree(directory)
            except OSError:
                app.logger.warning(
                    "Could not remove files for expired job %s; cleanup will retry.",
                    job_id,
                    exc_info=True,
                )
                continue
            store.remove(job_id)

    def cleanup_worker() -> None:
        stop_event = app.extensions["cleanup_stop"]
        while not stop_event.wait(float(app.config["CLEANUP_INTERVAL_SECONDS"])):
            try:
                cleanup_expired_jobs()
            except (OSError, *DATABASE_ERRORS, InputError):
                app.logger.warning("Job cleanup encountered an error.")

    app.extensions["cleanup_stop"] = threading.Event()
    cleanup_expired_jobs()
    if app.config["START_CLEANUP_THREAD"]:
        threading.Thread(
            target=cleanup_worker,
            name="job-cleanup",
            daemon=True,
        ).start()

    def run_job(job_id: str) -> None:
        try:
            job = store.get_for_worker(job_id)
            if job is None or job["deleted"]:
                return
            store.update(job_id, status="processing")
            directory = job_directory(job_id)
            template_paths = list((directory / "template").glob("*.xlsx"))
            if len(template_paths) != 1:
                store.update(
                    job_id,
                    status="failed",
                    error_message="Không tìm thấy template của tác vụ.",
                )
                return
            template_path = template_paths[0]
            output_name = build_output_path(
                template_path, course_id=job["course_id"]
            ).name
            output_path = directory / output_name
            script_path = project_root / "create_enrollment_excel.py"
            command = [
                sys.executable,
                str(script_path),
                "--template",
                str(template_path),
                "--responses",
                str(directory / f"responses-KHOA {job['course_id']}.xlsx"),
                "--images",
                str(directory / "images"),
                "--output",
                str(output_path),
            ]
            try:
                completed = subprocess.run(
                    command,
                    cwd=project_root,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=int(app.config["JOB_TIMEOUT_SECONDS"]),
                    check=False,
                )
            except subprocess.TimeoutExpired:
                store.update(
                    job_id,
                    status="failed",
                    error_message="Tác vụ quá thời gian xử lý cho phép.",
                )
                return
            except OSError:
                store.update(
                    job_id,
                    status="failed",
                    error_message="Không thể khởi chạy bộ tạo workbook.",
                )
                return

            latest = store.get_for_worker(job_id)
            if latest is None or latest["deleted"]:
                return
            if completed.returncode != 0 or not output_path.is_file():
                store.update(
                    job_id,
                    status="failed",
                    error_message=_safe_generation_error(completed.stderr),
                )
                if output_path.exists():
                    output_path.unlink()
                return
            store.update(
                job_id,
                status="completed",
                output_name=output_name,
                error_message="",
            )
        finally:
            slots = app.extensions["job_slots"]
            slots.release()
            latest = store.get_for_worker(job_id)
            if latest is not None and latest["deleted"]:
                directory = job_directory(job_id)
                if directory.exists():
                    shutil.rmtree(directory)
                store.remove(job_id)

    app.extensions["run_job"] = run_job

    @app.before_request
    def check_csrf() -> Any:
        if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
            return None
        if (
            app.config["AUTH_MODE"] == "strapi"
            and request.path.startswith("/api/")
            and request.headers.get("Authorization", "").startswith("Bearer ")
        ):
            return None
        if request.path.startswith("/api/") and current_user() is None:
            return None
        token = request.headers.get("X-CSRF-Token") or request.form.get(
            "csrf_token", ""
        )
        expected = session.get("_csrf_token", "")
        if not token or not expected or not hmac.compare_digest(token, expected):
            return jsonify(error="Yêu cầu không hợp lệ; hãy tải lại trang."), 400
        return None

    @app.after_request
    def add_security_headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self'; script-src 'self'; "
            "base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        )
        return response

    @app.get("/healthz")
    def health():
        return jsonify(status="ok")

    @app.get("/")
    def index():
        user = current_user()
        jobs = store.list_for_owner(user["id"]) if user else []
        return render_template(
            "index.html",
            user=user,
            jobs=jobs,
            templates=templates_for_view() if user else [],
            template_storage_size=store.template_storage_size() if user else 0,
            template_storage_limit=MAX_TEMPLATE_LIBRARY_BYTES,
            login_error=None,
        )

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if app.config["AUTH_MODE"] == "strapi":
            abort(404)
        if current_user() is not None:
            return redirect(url_for("index"))
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            remote_address = request.remote_addr or "unknown"
            throttle_key = hmac.new(
                str(app.config["SECRET_KEY"]).encode("utf-8"),
                remote_address.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            now = time.time()
            if store.login_is_locked(throttle_key, now):
                return render_template(
                    "index.html",
                    user=None,
                    jobs=[],
                    templates=[],
                    template_storage_size=0,
                    template_storage_limit=MAX_TEMPLATE_LIBRARY_BYTES,
                    login_error=(
                        "Đăng nhập tạm thời bị khóa do thử sai nhiều lần. "
                        "Vui lòng đợi 5 phút rồi thử lại."
                    ),
                ), 429

            user = store.get_user(username) if username else None
            password_hash = (
                user["password_hash"]
                if user is not None
                else app.config["DUMMY_PASSWORD_HASH"]
            )
            password_valid = len(password) <= MAX_PASSWORD_LENGTH and (
                check_password_hash(password_hash, password)
            )
            if user is None or not password_valid:
                store.record_login_failure(throttle_key, now)
                return render_template(
                    "index.html",
                    user=None,
                    jobs=[],
                    templates=[],
                    template_storage_size=0,
                    template_storage_limit=MAX_TEMPLATE_LIBRARY_BYTES,
                    login_error="Tên đăng nhập hoặc mật khẩu không đúng.",
                ), 401

            store.clear_login_failures(throttle_key)
            session.clear()
            session["user_id"] = user["username"]
            session["user_display"] = user["username"]
            session["auth_version"] = user["session_version"]
            session.permanent = True
            return redirect(url_for("index"))

        return render_template(
            "index.html",
            user=None,
            jobs=[],
            templates=[],
            template_storage_size=0,
            template_storage_limit=MAX_TEMPLATE_LIBRARY_BYTES,
            login_error=None,
        )

    @app.post("/logout")
    @login_required
    def logout():
        if app.config["AUTH_MODE"] == "strapi":
            abort(404)
        session.clear()
        return redirect(url_for("index"))

    @app.get("/api/templates")
    @login_required
    def list_templates():
        return jsonify(
            templates=templates_for_view(),
            storageSize=store.template_storage_size(),
            storageLimit=MAX_TEMPLATE_LIBRARY_BYTES,
        )

    @app.post("/api/templates")
    @login_required
    def upload_template():
        template_upload = request.files.get("template_file")
        if template_upload is None or not template_upload.filename:
            return jsonify(error="Hãy chọn workbook template .xlsx."), 400
        filename = _uploaded_basename(template_upload.filename)
        if Path(filename).suffix.casefold() != ".xlsx":
            return jsonify(error="Workbook template phải có định dạng .xlsx."), 400
        safe_filename = secure_filename(filename)
        if not safe_filename or Path(safe_filename).suffix.casefold() != ".xlsx":
            return jsonify(error="Tên workbook template không hợp lệ."), 400

        template_id = uuid.uuid4().hex
        temporary_path = templates_root / f".{template_id}.upload.xlsx"
        stored_path = template_path(template_id)
        try:
            size = _copy_stream(
                template_upload, temporary_path, MAX_UPLOAD_BYTES
            )
            _validate_template(temporary_path)
            lock = app.extensions["template_storage_lock"]
            with lock:
                if (
                    store.template_storage_size() + size
                    > MAX_TEMPLATE_LIBRARY_BYTES
                ):
                    return (
                        jsonify(
                            error=(
                                "Thư viện template đã đạt giới hạn 500 MB. "
                                "Hãy xóa template không còn dùng rồi thử lại."
                            )
                        ),
                        413,
                    )
                temporary_path.replace(stored_path)
                try:
                    store.add_template(
                        template_id, safe_filename, size, time.time()
                    )
                except DATABASE_ERRORS:
                    stored_path.unlink(missing_ok=True)
                    raise
            template = store.get_template(template_id)
            if template is not None:
                template["size_label"] = (
                    f"{template['size'] / (1024 * 1024):.1f} MB"
                )
                template["uploaded_at"] = time.strftime(
                    "%d/%m/%Y %H:%M",
                    time.localtime(template["created_at"]),
                )
            return jsonify(template=template), 201
        except InputError as error:
            return jsonify(error=str(error)), 400
        except (OSError, *DATABASE_ERRORS):
            app.logger.warning("Template upload could not be stored.")
            return (
                jsonify(error="Không thể lưu template. Hãy thử lại."),
                500,
            )
        finally:
            temporary_path.unlink(missing_ok=True)

    @app.delete("/api/templates/<template_id>")
    @login_required
    def delete_template(template_id: str):
        if not TEMPLATE_ID_PATTERN.fullmatch(template_id):
            abort(404)
        lock = app.extensions["template_storage_lock"]
        with lock:
            template = store.get_template(template_id)
            if template is None:
                abort(404)
            path = template_path(template_id)
            try:
                if path.exists():
                    path.unlink()
                store.remove_template(template_id)
            except OSError:
                app.logger.warning(
                    "Template deletion failed for %s.", template_id, exc_info=True
                )
                return (
                    jsonify(error="Không thể xóa template. Hãy thử lại."),
                    500,
                )
            except DATABASE_ERRORS:
                app.logger.warning(
                    "Template metadata deletion failed for %s.",
                    template_id,
                    exc_info=True,
                )
                return (
                    jsonify(
                        error=(
                            "Không cập nhật được thư viện template. "
                            "Hãy tải lại trang và thử lại."
                        )
                    ),
                    500,
                )
        return "", 204

    @app.post("/api/jobs")
    @login_required
    def create_job():
        template_id = request.form.get("template_id", "")
        if not TEMPLATE_ID_PATTERN.fullmatch(template_id):
            return jsonify(error="Hãy chọn một template trong thư viện."), 400

        response_upload = request.files.get("response_file")
        if response_upload is None or not response_upload.filename:
            return jsonify(error="Hãy chọn workbook phản hồi .xlsx."), 400
        response_name = _uploaded_basename(response_upload.filename)
        if Path(response_name).suffix.casefold() != ".xlsx":
            return jsonify(error="Workbook phản hồi phải có định dạng .xlsx."), 400
        try:
            course_id = extract_course_id(Path(response_name))
        except ValueError:
            return (
                jsonify(error="Tên workbook cần có mã khóa học, ví dụ KHOÁ 2.18."),
                400,
            )

        folder_uploads = request.files.getlist("images")
        zip_upload = request.files.get("images_zip")
        has_folder_files = any(
            upload and upload.filename for upload in folder_uploads
        )
        if has_folder_files and zip_upload and zip_upload.filename:
            return (
                jsonify(error="Chọn thư mục ảnh hoặc ZIP, không chọn cả hai."),
                400,
            )
        if zip_upload and zip_upload.filename:
            zip_name = _uploaded_basename(zip_upload.filename)
            if Path(zip_name).suffix.casefold() != ".zip":
                return jsonify(error="Ảnh dự phòng phải là tệp .zip."), 400

        job_id = uuid.uuid4().hex
        directory = job_directory(job_id)
        template_directory = directory / "template"
        image_folder = directory / "images"
        try:
            directory.mkdir(mode=0o700)
            template_directory.mkdir(mode=0o700)
            image_folder.mkdir(mode=0o700)
            with app.extensions["template_storage_lock"]:
                template = store.get_template(template_id)
                if template is None:
                    raise InputError(
                        "Template đã bị xóa khỏi thư viện. Hãy chọn lại."
                    )
                source_template = template_path(template_id)
                if not source_template.is_file():
                    raise InputError(
                        "Tệp template không còn tồn tại trên máy chủ."
                    )
                job_template_path = template_directory / template["filename"]
                shutil.copyfile(source_template, job_template_path)
            _validate_template(job_template_path)

            response_path = directory / f"responses-KHOA {course_id}.xlsx"
            response_size = _copy_stream(
                response_upload, response_path, MAX_RESPONSE_BYTES
            )
            if response_size > MAX_RESPONSE_BYTES:
                raise InputError("Workbook phản hồi vượt quá 25 MB.")
            _validate_xlsx(response_path)

            if zip_upload and zip_upload.filename:
                zip_path = directory / "photos.zip"
                _copy_stream(zip_upload, zip_path, MAX_UPLOAD_BYTES)
                image_count = _extract_photo_zip(zip_path, image_folder)
                zip_path.unlink()
            else:
                image_count = _save_folder_uploads(
                    folder_uploads, image_folder
                )
            try:
                image_map = find_images(image_folder)
            except ValueError as error:
                if "more than one image starts with number" in str(error).casefold():
                    raise InputError(
                        "Có nhiều ảnh cùng số thứ tự; hãy giữ một ảnh cho mỗi STT."
                    ) from error
                raise
            course_id, student_count = _response_summary(
                job_template_path, response_path
            )
            warnings = _warnings_for_inputs(
                student_count,
                set(image_map),
                image_count - len(image_map),
            )
            store.create(
                job_id,
                current_user()["id"],
                course_id,
                student_count,
                len(image_map),
                warnings,
                time.time(),
            )
        except InputError as error:
            if directory.exists():
                shutil.rmtree(directory)
            return jsonify(error=str(error)), 400
        except (OSError, ValueError, zipfile.BadZipFile) as error:
            if directory.exists():
                shutil.rmtree(directory)
            app.logger.warning("Input validation failed.")
            return (
                jsonify(
                    error=(
                        "Không thể kiểm tra tệp. Hãy xác nhận workbook, "
                        "template và ảnh đúng định dạng."
                    )
                ),
                400,
            )

        return (
            jsonify(
                id=job_id,
                status="ready",
                courseId=course_id,
                responseName=response_name,
                studentCount=student_count,
                imageCount=len(image_map),
                warnings=warnings,
                expiresInSeconds=JOB_TTL_SECONDS,
            ),
            201,
        )

    def owned_job(job_id: str) -> dict[str, Any] | None:
        return store.get(job_id, current_user()["id"])

    @app.post("/api/jobs/<job_id>/generate")
    @login_required
    def generate_job_route(job_id: str):
        job = owned_job(job_id)
        if job is None:
            abort(404)
        if job["status"] != "ready":
            return jsonify(error="Tác vụ không ở trạng thái sẵn sàng."), 409
        slots = app.extensions["job_slots"]
        if not slots.acquire(blocking=False):
            return jsonify(error="Máy chủ đang bận; hãy thử lại sau."), 429
        if not store.queue(job_id):
            slots.release()
            return jsonify(error="Tác vụ không ở trạng thái sẵn sàng."), 409
        if app.config["RUN_JOBS_INLINE"]:
            run_job(job_id)
        else:
            try:
                app.extensions["job_executor"].submit(run_job, job_id)
            except RuntimeError:
                slots.release()
                store.update(job_id, status="ready")
                return jsonify(error="Không thể xếp hàng tác vụ; hãy thử lại."), 503
        updated = owned_job(job_id)
        return jsonify(job=updated), 202

    @app.get("/api/jobs/<job_id>")
    @login_required
    def job_status(job_id: str):
        job = owned_job(job_id)
        if job is None:
            abort(404)
        return jsonify(job=job)

    @app.get("/api/jobs/<job_id>/download")
    @login_required
    def download_job(job_id: str):
        job = owned_job(job_id)
        if job is None:
            abort(404)
        if job["status"] != "completed" or not job["output_name"]:
            return jsonify(error="Workbook chưa sẵn sàng để tải."), 409
        directory = job_directory(job_id)
        output_path = directory / job["output_name"]
        if not output_path.is_file():
            return jsonify(error="Tệp kết quả đã hết hạn hoặc không còn tồn tại."), 404
        return send_file(
            output_path,
            as_attachment=True,
            download_name=job["output_name"],
            mimetype=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
            max_age=0,
        )

    @app.delete("/api/jobs/<job_id>")
    @login_required
    def delete_job(job_id: str):
        status = store.mark_deleted(job_id, current_user()["id"])
        if status is None:
            abort(404)
        if status != "processing":
            directory = job_directory(job_id)
            if directory.exists():
                shutil.rmtree(directory)
            store.remove(job_id)
        return "", 204

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(_error):
        return jsonify(error="Tổng dung lượng upload vượt quá 500 MB."), 413

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        if request.path.startswith("/api/"):
            return jsonify(error=error.description), error.code
        return error

    return app
