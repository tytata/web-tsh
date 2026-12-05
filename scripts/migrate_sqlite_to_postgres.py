from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

from webapp.app import JobStore, _safe_job_directory, _safe_template_path


def migrate(source_database: Path, storage_root: Path, database_url: str) -> tuple[int, int]:
    if not source_database.is_file():
        raise FileNotFoundError(f"Không tìm thấy database nguồn: {source_database}")

    storage_root = storage_root.resolve()
    jobs_root = storage_root / "jobs"
    templates_root = storage_root / "templates"
    source = sqlite3.connect(source_database)
    source.row_factory = sqlite3.Row
    try:
        jobs = source.execute(
            """
            SELECT id, owner_id, status, course_id, student_count, image_count,
                   warnings, output_name, error_message, created_at, updated_at,
                   expires_at, deleted
            FROM jobs
            """
        ).fetchall()
        templates = source.execute(
            "SELECT id, filename, size, created_at FROM templates"
        ).fetchall()
    finally:
        source.close()

    for template in templates:
        path = _safe_template_path(templates_root, template["id"])
        if not path.is_file() or path.stat().st_size != template["size"]:
            raise RuntimeError(
                f"Template {template['id']} không khớp metadata hoặc thiếu tệp."
            )

    for job in jobs:
        if not job["deleted"] and job["expires_at"] > 0:
            directory = _safe_job_directory(jobs_root, job["id"])
            if not directory.is_dir():
                raise RuntimeError(
                    f"Thiếu thư mục của tác vụ còn lưu: {job['id']}."
                )

    store = JobStore(database_url, None, initialize_local_auth=False)
    with store.connection() as connection:
        for job in jobs:
            connection.execute(
                """
                INSERT INTO jobs (
                    id, owner_id, status, course_id, student_count, image_count,
                    warnings, output_name, error_message, created_at, updated_at,
                    expires_at, deleted
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO NOTHING
                """,
                tuple(job),
            )
        for template in templates:
            connection.execute(
                """
                INSERT INTO templates (id, filename, size, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO NOTHING
                """,
                tuple(template),
            )

        for job in jobs:
            migrated = connection.execute(
                "SELECT id FROM jobs WHERE id = ?", (job["id"],)
            ).fetchone()
            if migrated is None:
                raise RuntimeError(f"Không xác minh được tác vụ {job['id']}.")
        for template in templates:
            migrated = connection.execute(
                "SELECT id FROM templates WHERE id = ?", (template["id"],)
            ).fetchone()
            if migrated is None:
                raise RuntimeError(
                    f"Không xác minh được template {template['id']}."
                )

    return len(jobs), len(templates)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Chuyển metadata converter từ SQLite sang PostgreSQL."
    )
    parser.add_argument("--source-database", type=Path, required=True)
    parser.add_argument("--storage-root", type=Path, required=True)
    args = parser.parse_args()

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        parser.error("Cần đặt DATABASE_URL trong môi trường bảo mật.")

    jobs, templates = migrate(
        args.source_database,
        args.storage_root,
        database_url,
    )
    print(
        f"Đã xác minh {jobs} tác vụ và {templates} template. "
        "SQLite nguồn và các tệp lưu trữ được giữ nguyên."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
