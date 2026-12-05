import io
import json
import re
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from unittest.mock import patch

from openpyxl import Workbook, load_workbook
from PIL import Image
from werkzeug.security import check_password_hash, generate_password_hash

from create_enrollment_excel import TEMPLATE_NAME
from scripts.set_admin_password import main as set_admin_password
from test_create_enrollment_excel import create_template
from webapp.app import JobStore, _response_summary, create_app
RESPONSE_HEADERS = [
    "Timestamp",
    "Ảnh chân dung",
    "HỌ và TÊN",
    "GIỚI TÍNH",
    "NGÀY/THÁNG/NĂM SINH",
    "Nghề Nghiệp",
    "NƠI Ở HIỆN NAY",
    "SỐ ĐIỆN THOẠI",
    "TÌNH TRẠNG SỨC KHỎE HIỆN TẠI",
    "NGƯỜI GIỚI THIỆU",
    "SỐ ĐIỆN THOẠI NGƯỜI GIỚI THIỆU",
    "ĐÃ HỌC LỚP SƠ CẤP Ở ĐÂU?",
    "NGÀY HỌC LỚP ĐÃ HỌC LỚP SƠ CẤP?",
    "GH",
    "ZALO",
]


def response_workbook(include_gh: bool = True) -> io.BytesIO:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Form Responses 1"
    headers = RESPONSE_HEADERS[:]
    values = [
        "2026-11-20",
        "upload-1",
        "Nguyễn Văn Test",
        "Nam",
        "01/02/1990",
        "Giáo viên",
        "Hà Nội",
        "0123456789",
        "Tốt",
        "Người giới thiệu",
        "0987654321",
        "Online",
        "01/03/2026",
        "GH-Test",
        "Zalo-Test",
    ]
    if not include_gh:
        gh_column = headers.index("GH")
        headers.pop(gh_column)
        values.pop(gh_column)
    sheet.append(headers)
    sheet.append(values)
    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def photo() -> io.BytesIO:
    image = Image.new("RGB", (37, 23), "green")
    output = io.BytesIO()
    image.save(output, format="PNG")
    output.seek(0)
    return output


class EnrollmentWebAppTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.template_path = Path(self.temporary_directory.name) / TEMPLATE_NAME
        create_template(self.template_path)
        self.template_bytes = self.template_path.read_bytes()
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret-key",
                "ADMIN_INITIAL_PASSWORD": "initial-admin-password",
                "STORAGE_ROOT": self.temporary_directory.name,
                "START_CLEANUP_THREAD": False,
                "RUN_JOBS_INLINE": True,
                "SESSION_COOKIE_SECURE": False,
            }
        )
        self.assertNotIn("TEMPLATE_PATH", self.app.config)
        self.client = self.app.test_client()
        self.client.get("/")
        with self.client.session_transaction() as session:
            self.csrf_token = session["_csrf_token"]
        response = self.client.post(
            "/login",
            data={
                "csrf_token": self.csrf_token,
                "username": "admin",
                "password": "initial-admin-password",
            },
        )
        if response.status_code != 302:
            raise AssertionError("Test admin login failed.")
        self.client.get("/")
        with self.client.session_transaction() as session:
            self.csrf_token = session["_csrf_token"]
        upload = self.upload_template()
        if upload.status_code != 201:
            raise AssertionError(
                f"Test template upload failed: {upload.status_code} "
                f"{upload.get_data(as_text=True)}"
            )
        self.template_id = upload.get_json()["template"]["id"]

    def tearDown(self):
        self.app.extensions["job_executor"].shutdown(wait=True)
        self.temporary_directory.cleanup()

    def post_upload(
        self,
        photo_zip=None,
        response_course_id="2.19",
        include_gh=True,
        template_id=None,
        include_template=True,
    ):
        data = {
            "response_file": (
                response_workbook(include_gh=include_gh),
                f"Responses KHOA {response_course_id}.xlsx",
            ),
        }
        if include_template:
            data["template_id"] = template_id or self.template_id
        if photo_zip is None:
            data["images"] = [(photo(), "1.Student.png")]
        else:
            data["images_zip"] = (photo_zip, "photos.zip")
        return self.client.post(
            "/api/jobs",
            data=data,
            headers={"X-CSRF-Token": self.csrf_token},
            content_type="multipart/form-data",
        )

    def upload_template(
        self,
        filename=TEMPLATE_NAME,
        contents=None,
    ):
        return self.client.post(
            "/api/templates",
            data={
                "template_file": (
                    io.BytesIO(
                        self.template_bytes if contents is None else contents
                    ),
                    filename,
                )
            },
            headers={"X-CSRF-Token": self.csrf_token},
            content_type="multipart/form-data",
        )

    def test_api_requires_login_and_csrf(self):
        anonymous = self.app.test_client()
        response = anonymous.post("/api/jobs")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(anonymous.get("/api/templates").status_code, 401)
        self.assertEqual(anonymous.post("/api/templates").status_code, 401)

        response = self.client.post("/api/jobs")
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/templates")
        self.assertEqual(response.status_code, 400)

    def test_password_is_hashed_in_sqlite(self):
        store = self.app.extensions["job_store"]
        user = store.get_user("admin")

        self.assertIsNotNone(user)
        self.assertNotEqual(
            user["password_hash"],
            "initial-admin-password",
        )
        self.assertTrue(
            check_password_hash(
                user["password_hash"],
                "initial-admin-password",
            )
        )
        restarted_store = JobStore(store.path, None)
        restarted_user = restarted_store.get_user("admin")
        self.assertEqual(
            restarted_user["password_hash"],
            user["password_hash"],
        )

    def test_empty_database_requires_initial_admin_password(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(
                RuntimeError, "ADMIN_INITIAL_PASSWORD"
            ):
                create_app(
                    {
                        "SECRET_KEY": "test-secret-key",
                        "STORAGE_ROOT": directory,
                        "START_CLEANUP_THREAD": False,
                    }
                )

    def test_bad_passwords_are_rate_limited(self):
        client = self.app.test_client()
        client.get("/")
        with client.session_transaction() as session:
            csrf_token = session["_csrf_token"]

        for _ in range(5):
            response = client.post(
                "/login",
                data={
                    "csrf_token": csrf_token,
                    "username": "admin",
                    "password": "incorrect-password",
                },
            )
            self.assertEqual(response.status_code, 401)

        response = client.post(
            "/login",
            data={
                "csrf_token": csrf_token,
                "username": "admin",
                "password": "incorrect-password",
            },
        )
        self.assertEqual(response.status_code, 429)


    def test_password_script_updates_hash_and_revokes_sessions(self):
        database = self.app.extensions["job_store"].path
        new_password = "new-admin-password"
        with patch(
            "scripts.set_admin_password.getpass.getpass",
            side_effect=[new_password, new_password],
        ), patch(
            "sys.argv",
            ["set_admin_password.py", "--database", str(database)],
        ):
            self.assertEqual(set_admin_password(), 0)

        response = self.client.get("/")
        self.assertIn(b'name="username"', response.data)
        with self.client.session_transaction() as session:
            csrf_token = session["_csrf_token"]
        response = self.client.post(
            "/login",
            data={
                "csrf_token": csrf_token,
                "username": "admin",
                "password": new_password,
            },
        )
        self.assertEqual(response.status_code, 302)

    def test_upload_generate_download_and_user_isolation(self):
        preview = self.post_upload()
        self.assertEqual(preview.status_code, 201)
        preview_data = preview.get_json()
        self.assertEqual(preview_data["courseId"], "2.19")
        self.assertEqual(preview_data["studentCount"], 1)
        self.assertEqual(preview_data["imageCount"], 1)
        self.assertEqual(
            preview_data["responseName"],
            "Responses KHOA 2.19.xlsx",
        )

        job_id = preview_data["id"]
        job_directory = Path(self.temporary_directory.name) / "jobs" / job_id
        uploaded_templates = list((job_directory / "template").glob("*.xlsx"))
        self.assertEqual(len(uploaded_templates), 1)
        self.assertEqual(uploaded_templates[0].read_bytes(), self.template_bytes)
        library_template = (
            Path(self.temporary_directory.name)
            / "templates"
            / f"{self.template_id}.xlsx"
        )
        self.assertEqual(library_template.read_bytes(), self.template_bytes)

        response = self.client.post(
            f"/api/jobs/{job_id}/generate",
            headers={"X-CSRF-Token": self.csrf_token},
        )
        self.assertEqual(response.status_code, 202)
        generated_job = response.get_json()["job"]
        self.assertEqual(generated_job["status"], "completed")
        self.assertTrue(generated_job["output_name"].startswith("2.19.DS_"))

        download = self.client.get(f"/api/jobs/{job_id}/download")
        self.assertEqual(download.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(download.data)) as archive:
            self.assertIsNone(archive.testzip())
        download.close()

        with self.client.session_transaction() as session:
            session["user_id"] = "student-2"
            session["auth_version"] = 0
        with self.app.extensions["job_store"].connection() as connection:
            connection.execute(
                """
                INSERT INTO users (
                    username, password_hash, created_at, updated_at
                ) VALUES (?, ?, 0, 0)
                """,
                ("student-2", generate_password_hash("another-test-password")),
            )
        self.assertEqual(self.client.get(f"/api/jobs/{job_id}").status_code, 404)

    def test_generates_one_level_template_when_response_has_no_gh_column(self):
        template_workbook = load_workbook(io.BytesIO(self.template_bytes))
        for sheet in template_workbook.worksheets:
            sheet.title = sheet.title.replace("2.18", "1.xx")
            for row in sheet.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str):
                        cell.value = cell.value.replace("2.18", "1.xx")
                        cell.value = cell.value.replace("2.xx", "1.xx")
        template_stream = io.BytesIO()
        template_workbook.save(template_stream)
        template_workbook.close()

        uploaded_template = self.upload_template(
            filename="1.xx.DS Phân công - ddmmyyy.xlsx",
            contents=template_stream.getvalue(),
        )
        self.assertEqual(uploaded_template.status_code, 201)
        preview = self.post_upload(
            response_course_id="1.53",
            include_gh=False,
            template_id=uploaded_template.get_json()["template"]["id"],
        )
        self.assertEqual(preview.status_code, 201)
        job_id = preview.get_json()["id"]

        generated = self.client.post(
            f"/api/jobs/{job_id}/generate",
            headers={"X-CSRF-Token": self.csrf_token},
        )
        self.assertEqual(generated.status_code, 202)
        generated_job = generated.get_json()["job"]
        self.assertEqual(generated_job["status"], "completed")
        self.assertTrue(generated_job["output_name"].startswith("1.53."))

        download = self.client.get(f"/api/jobs/{job_id}/download")
        self.assertEqual(download.status_code, 200)
        workbook = load_workbook(io.BytesIO(download.data), data_only=False)
        self.assertEqual(
            workbook.sheetnames,
            [
                "Form Responses_1.53",
                "DanhSach_HV_1.53",
                "DanhSach_HV_1.53_GH",
                "DSHV_DiemDanh_1.53",
            ],
        )
        self.assertIsNone(workbook.worksheets[0]["N2"].value)
        self.assertIsNone(workbook.worksheets[1]["N3"].value)
        self.assertIsNone(workbook.worksheets[3]["M2"].value)
        workbook.close()
        download.close()

    def test_rejects_missing_or_invalid_template(self):
        missing_template = self.post_upload(include_template=False)
        self.assertEqual(missing_template.status_code, 400)
        self.assertIn("template", missing_template.get_json()["error"].casefold())

        invalid_extension = self.upload_template(filename="template.xls")
        self.assertEqual(invalid_extension.status_code, 400)

        workbook = Workbook()
        workbook.active.title = "Only one sheet"
        invalid_template = io.BytesIO()
        workbook.save(invalid_template)
        invalid_template.seek(0)
        invalid_structure = self.upload_template(
            filename="invalid.xlsx",
            contents=invalid_template.getvalue(),
        )
        self.assertEqual(invalid_structure.status_code, 400)
        self.assertIn("4 worksheet", invalid_structure.get_json()["error"])
        templates = self.app.extensions["job_store"].list_templates()
        self.assertEqual(len(templates), 1)

    def test_deleting_job_removes_job_copy_but_keeps_library_template(self):
        response = self.post_upload()
        self.assertEqual(response.status_code, 201)
        job_id = response.get_json()["id"]
        job_directory = Path(self.temporary_directory.name) / "jobs" / job_id
        self.assertTrue(list((job_directory / "template").glob("*.xlsx")))

        deleted = self.client.delete(
            f"/api/jobs/{job_id}",
            headers={"X-CSRF-Token": self.csrf_token},
        )

        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(job_directory.exists())
        self.assertTrue(
            (
                Path(self.temporary_directory.name)
                / "templates"
                / f"{self.template_id}.xlsx"
            ).is_file()
        )

    def test_template_library_survives_restart_and_can_be_reused(self):
        store = JobStore(
            self.app.extensions["job_store"].path,
            None,
        )
        templates = store.list_templates()
        self.assertEqual(len(templates), 1)
        self.assertEqual(templates[0]["id"], self.template_id)
        self.assertTrue(
            (
                Path(self.temporary_directory.name)
                / "templates"
                / f"{self.template_id}.xlsx"
            ).is_file()
        )
        response = self.client.get("/api/templates")
        self.assertEqual(response.status_code, 200)
        template_list = response.get_json()
        self.assertEqual(
            [template["id"] for template in template_list["templates"]],
            [self.template_id],
        )
        self.assertEqual(template_list["storageSize"], len(self.template_bytes))
        self.assertEqual(template_list["storageLimit"], 500 * 1024 * 1024)

        first_job = self.post_upload()
        second_job = self.post_upload()
        self.assertEqual(first_job.status_code, 201)
        self.assertEqual(second_job.status_code, 201)
        for response in (first_job, second_job):
            job_id = response.get_json()["id"]
            job_templates = list(
                (
                    Path(self.temporary_directory.name)
                    / "jobs"
                    / job_id
                    / "template"
                ).glob("*.xlsx")
            )
            self.assertEqual(len(job_templates), 1)
            self.assertEqual(job_templates[0].read_bytes(), self.template_bytes)

    def test_template_library_limit_rejects_upload_without_changes(self):
        store = self.app.extensions["job_store"]
        existing_size = store.template_storage_size()
        templates_before = store.list_templates()
        with patch(
            "webapp.app.MAX_TEMPLATE_LIBRARY_BYTES",
            existing_size + len(self.template_bytes) - 1,
        ):
            response = self.upload_template(filename="second.xlsx")

        self.assertEqual(response.status_code, 413)
        self.assertIn("500 MB", response.get_json()["error"])
        self.assertEqual(store.list_templates(), templates_before)
        self.assertEqual(store.template_storage_size(), existing_size)

    def test_template_delete_failure_keeps_library_entry(self):
        with patch(
            "pathlib.Path.unlink",
            side_effect=PermissionError("Access denied"),
        ):
            response = self.client.delete(
                f"/api/templates/{self.template_id}",
                headers={"X-CSRF-Token": self.csrf_token},
            )

        self.assertEqual(response.status_code, 500)
        store = self.app.extensions["job_store"]
        self.assertIsNotNone(store.get_template(self.template_id))
        self.assertTrue(
            (
                Path(self.temporary_directory.name)
                / "templates"
                / f"{self.template_id}.xlsx"
            ).is_file()
        )

    def test_deleting_library_template_preserves_existing_job_copy(self):
        response = self.post_upload()
        self.assertEqual(response.status_code, 201)
        job_id = response.get_json()["id"]
        job_directory = Path(self.temporary_directory.name) / "jobs" / job_id
        job_template = next((job_directory / "template").glob("*.xlsx"))

        deleted = self.client.delete(
            f"/api/templates/{self.template_id}",
            headers={"X-CSRF-Token": self.csrf_token},
        )

        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(
            (
                Path(self.temporary_directory.name)
                / "templates"
                / f"{self.template_id}.xlsx"
            ).exists()
        )
        self.assertEqual(job_template.read_bytes(), self.template_bytes)
        self.assertEqual(
            self.client.post(
                f"/api/jobs/{job_id}/generate",
                headers={"X-CSRF-Token": self.csrf_token},
            ).get_json()["job"]["status"],
            "completed",
        )

    def test_startup_continues_when_expired_job_directory_cannot_be_removed(self):
        store = self.app.extensions["job_store"]
        job_id = uuid.uuid4().hex
        store.create(
            job_id,
            "admin",
            "2.19",
            1,
            0,
            [],
            now=0,
        )
        job_directory = (
            Path(self.temporary_directory.name) / "jobs" / job_id
        )
        (job_directory / "images").mkdir(parents=True)

        config = {
            "SECRET_KEY": "test-secret-key",
            "ADMIN_INITIAL_PASSWORD": "initial-admin-password",
            "STORAGE_ROOT": self.temporary_directory.name,
            "START_CLEANUP_THREAD": False,
            "RUN_JOBS_INLINE": True,
            "SESSION_COOKIE_SECURE": False,
        }
        with patch(
            "webapp.app.shutil.rmtree",
            side_effect=PermissionError("Access denied"),
        ):
            restarted_app = create_app(config)

        try:
            restarted_store = restarted_app.extensions["job_store"]
            self.assertIsNotNone(restarted_store.get_for_worker(job_id))
            self.assertTrue(job_directory.exists())
        finally:
            restarted_app.extensions["job_executor"].shutdown(wait=True)

        retried_app = create_app(config)
        try:
            retried_store = retried_app.extensions["job_store"]
            self.assertIsNone(retried_store.get_for_worker(job_id))
            self.assertFalse(job_directory.exists())
        finally:
            retried_app.extensions["job_executor"].shutdown(wait=True)

    def test_rejects_unsafe_zip_member(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as zipped:
            zipped.writestr("../outside.png", photo().getvalue())
        archive.seek(0)

        response = self.post_upload(archive)

        self.assertEqual(response.status_code, 400)
        self.assertIn("đường dẫn", response.get_json()["error"].casefold())

    def test_accepts_photo_zip_fallback(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as zipped:
            zipped.writestr("class/1.Student.png", photo().getvalue())
        archive.seek(0)

        response = self.post_upload(archive)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["imageCount"], 1)

    def test_preview_handles_response_worksheet_without_dimension(self):
        source = response_workbook()
        response_path = (
            Path(self.temporary_directory.name) / "Responses KHOA 2.19.xlsx"
        )
        with zipfile.ZipFile(source) as original, zipfile.ZipFile(
            response_path, "w", compression=zipfile.ZIP_DEFLATED
        ) as rewritten:
            removed_dimension = False
            for entry in original.infolist():
                contents = original.read(entry.filename)
                if entry.filename == "xl/worksheets/sheet1.xml":
                    contents, replacements = re.subn(
                        rb"<dimension\b[^>]*/>",
                        b"",
                        contents,
                        count=1,
                    )
                    self.assertEqual(replacements, 1)
                    removed_dimension = True
                rewritten.writestr(entry, contents)
        self.assertTrue(removed_dimension)

        summary = _response_summary(
            self.template_path,
            response_path,
        )

        self.assertEqual(summary, ("2.19", 1))

    def test_page_includes_client_script_and_security_headers(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"app.js", response.data)
        self.assertIn(b'name="template_file"', response.data)
        self.assertIn(b'name="template_id"', response.data)
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertIn("no-store", response.headers["Cache-Control"])


class StrapiAuthModeTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret-key",
                "STORAGE_ROOT": self.temporary_directory.name,
                "AUTH_MODE": "strapi",
                "STRAPI_AUTH_VERIFY_URL": "http://strapi:1337/api/auth/converter/verify",
                "CONVERTER_SERVICE_TOKEN": "service-test-token",
                "START_CLEANUP_THREAD": False,
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.app.extensions["job_executor"].shutdown(wait=True)
        self.temporary_directory.cleanup()

    def test_strapi_mode_does_not_create_local_accounts(self):
        store = self.app.extensions["job_store"]
        with store.connection() as connection:
            user_table = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'users'"
            ).fetchone()
        self.assertIsNone(user_table)

    def test_strapi_production_requires_postgres(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(RuntimeError, "DATABASE_URL"):
                create_app(
                    {
                        "SECRET_KEY": "test-secret-key",
                        "STORAGE_ROOT": directory,
                        "AUTH_MODE": "strapi",
                        "STRAPI_AUTH_VERIFY_URL": "http://strapi:1337/api/auth/converter/verify",
                        "CONVERTER_SERVICE_TOKEN": "service-test-token",
                        "START_CLEANUP_THREAD": False,
                    }
                )

    def test_strapi_admin_token_authorizes_converter_api_without_csrf(self):
        authorization_result = {
            "authorized": True,
            "user": {"id": 42, "roleName": "admin"},
        }
        with patch(
            "webapp.app.urlopen",
            return_value=io.BytesIO(
                json.dumps(authorization_result).encode()
            ),
        ) as verify:
            response = self.client.get(
                "/api/templates",
                headers={"Authorization": "Bearer user-jwt"},
            )

        self.assertEqual(response.status_code, 200)
        verification_request = verify.call_args.args[0]
        self.assertEqual(
            verification_request.get_header("Authorization"),
            "Bearer user-jwt",
        )
        self.assertEqual(
            verification_request.get_header("X-converter-service-token"),
            "service-test-token",
        )

    def test_missing_user_token_is_rejected_without_calling_strapi(self):
        with patch("webapp.app.urlopen") as verify:
            response = self.client.get("/api/templates")

        self.assertEqual(response.status_code, 401)
        verify.assert_not_called()

    def test_strapi_rejection_denies_api_access(self):
        rejected = HTTPError(
            "http://strapi:1337/api/auth/converter/verify",
            403,
            "Forbidden",
            {},
            None,
        )
        with patch("webapp.app.urlopen", side_effect=rejected):
            response = self.client.get(
                "/api/templates",
                headers={"Authorization": "Bearer user-jwt"},
            )

        self.assertEqual(response.status_code, 401)

    def test_strapi_unavailable_returns_service_error(self):
        with patch(
            "webapp.app.urlopen",
            side_effect=URLError("connection refused"),
        ):
            response = self.client.get(
                "/api/templates",
                headers={"Authorization": "Bearer user-jwt"},
            )

        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
