import importlib.util
import sys
import tempfile
import types
import unittest
from datetime import date
from io import BytesIO, StringIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile
from unittest.mock import Mock, patch

from openpyxl import Workbook, load_workbook
from openpyxl.styles import PatternFill
from openpyxl.worksheet.table import Table
from PIL import Image

from create_enrollment_excel import (
    IMAGE_FOLDER_NAME,
    RESPONSES_NAME,
    build_output_path,
    browse_for_template,
    create_workbook,
    get_cell_image_media,
    main,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

try:
    import winreg
except ImportError:
    winreg = None


def has_excel_com() -> bool:
    if sys.platform != "win32" or importlib.util.find_spec("win32com") is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "Excel.Application\\CLSID"):
            return True
    except (AttributeError, OSError):
        return False


EXCEL_COM_AVAILABLE = has_excel_com()


LONG_COURSE_DATE_HEADER = (
    "NGÀY HỌC LỚP ĐÃ HỌC LỚP SƠ CẤP?\n"
    "ví dụ: ngày học sơ cấp ngày 18 tháng 12 năm 2024 thì điền: 18/12/2024"
)


class EnrollmentCliTests(unittest.TestCase):
    def test_browse_for_template_uses_xlsx_file_picker(self):
        selected_template = Path("selected-template.xlsx")
        dialog = Mock(return_value=str(selected_template))
        tkinter_module = types.ModuleType("tkinter")
        tkinter_module.TclError = RuntimeError
        tkinter_module.filedialog = types.SimpleNamespace(
            askopenfilename=dialog
        )

        with patch.dict(sys.modules, {"tkinter": tkinter_module}):
            selected = browse_for_template(PROJECT_ROOT)

        self.assertEqual(selected, selected_template)
        dialog.assert_called_once_with(
            title="Select the formatted Excel template",
            initialdir=str(PROJECT_ROOT),
            filetypes=[("Excel workbooks", "*.xlsx")],
        )

    def test_main_uses_browsed_template_when_argument_is_omitted(self):
        selected_template = Path("selected-template.xlsx")

        with (
            patch("sys.argv", ["create_enrollment_excel.py"]),
            patch(
                "create_enrollment_excel.browse_for_template",
                return_value=selected_template,
            ) as browse,
            patch("create_enrollment_excel.create_workbook") as create,
        ):
            result = main()

        self.assertEqual(result, 0)
        browse.assert_called_once_with(PROJECT_ROOT)
        create.assert_called_once_with(
            selected_template,
            PROJECT_ROOT / RESPONSES_NAME,
            PROJECT_ROOT / IMAGE_FOLDER_NAME,
            None,
        )

    def test_main_does_not_generate_when_template_picker_is_cancelled(self):
        error_output = StringIO()
        with (
            patch("sys.argv", ["create_enrollment_excel.py"]),
            patch(
                "create_enrollment_excel.browse_for_template",
                return_value=None,
            ),
            patch("create_enrollment_excel.create_workbook") as create,
            patch("sys.stderr", error_output),
        ):
            result = main()

        self.assertEqual(result, 1)
        self.assertIn("Template selection was cancelled.", error_output.getvalue())
        create.assert_not_called()

    def test_main_skips_picker_when_template_argument_is_provided(self):
        selected_template = Path("selected-template.xlsx")

        with (
            patch(
                "sys.argv",
                ["create_enrollment_excel.py", "--template", str(selected_template)],
            ),
            patch("create_enrollment_excel.browse_for_template") as browse,
            patch("create_enrollment_excel.create_workbook") as create,
        ):
            result = main()

        self.assertEqual(result, 0)
        browse.assert_not_called()
        create.assert_called_once_with(
            selected_template,
            PROJECT_ROOT / RESPONSES_NAME,
            PROJECT_ROOT / IMAGE_FOLDER_NAME,
            None,
        )

STUDENT_HEADERS = [
    "STT",
    "HỌ và TÊN",
    "GIỚI TÍNH",
    "NGÀY SINH",
    "Nghề Nghiệp",
    "NƠI Ở HIỆN NAY",
    "SỐ ĐIỆN THOẠI",
    "TÌNH TRẠNG SỨC KHỎE HIỆN TẠI",
    "NGƯỜI GIỚI THIỆU",
    "SỐ ĐIỆN THOẠI NGƯỜI GIỚI THIỆU",
    "ĐÃ HỌC LỚP SƠ CẤP Ở ĐÂU?",
    LONG_COURSE_DATE_HEADER,
]

SOURCE_HEADERS = [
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


def add_table(sheet, table_name, cell_range):
    sheet.add_table(Table(displayName=table_name, ref=cell_range))


def create_template(path):
    workbook = Workbook()
    response_sheet = workbook.active
    response_sheet.title = "Form Responses_2.18"
    response_headers = STUDENT_HEADERS[:]
    response_headers.extend(["Ảnh", "GH", "ZALO"])
    response_sheet.append(response_headers)
    for student_number in range(1, 4):
        response_sheet.append([student_number] + ["old value"] * 14)
    response_sheet["A2"].fill = PatternFill("solid", fgColor="FFFF0000")
    response_sheet.column_dimensions["M"].width = 14
    add_table(response_sheet, "Form_Responses", "A1:O4")

    list_headers = STUDENT_HEADERS + ["Tên đăng nhập", "GH", "ZALO"]
    for title, table_name, heading in (
        (
            "DanhSach_HV_2.18",
            "Form_Responses3",
            "Danh sách học viên khóa 2.18",
        ),
        (
            "DanhSach_HV_2.18_GH",
            "Form_Responses35",
            "Danh sách học viên khóa 2.xx",
        ),
    ):
        sheet = workbook.create_sheet(title)
        sheet.merge_cells("A1:O1")
        sheet["A1"] = heading
        for column, header in enumerate(list_headers, start=1):
            sheet.cell(2, column).value = header
        for student_number in range(1, 4):
            row_number = student_number + 2
            sheet.cell(row_number, 1).value = student_number
            sheet.cell(row_number, 2).value = "old value"
            sheet.cell(row_number, 13).value = (
                f'=CONCATENATE({table_name}[[#This Row],[STT]],'
                f'".",{table_name}[[#This Row],[HỌ và TÊN]])'
            )
        sheet.column_dimensions["E"].hidden = True
        sheet["A3"].fill = PatternFill("solid", fgColor="FFFF0000")
        add_table(sheet, table_name, "A2:O5")

    attendance_sheet = workbook.create_sheet("DSHV_DiemDanh_2.18")
    attendance_headers = STUDENT_HEADERS + ["GH", "ZALO", "day1", "day2", "day3"]
    for column, header in enumerate(attendance_headers, start=1):
        attendance_sheet.cell(1, column).value = header
    for student_number in range(1, 4):
        attendance_sheet.cell(student_number + 1, 1).value = student_number
        attendance_sheet.cell(student_number + 1, 2).value = "old value"
        attendance_sheet.cell(student_number + 1, 15).value = "x"
    add_table(attendance_sheet, "Form_Responses4", "A1:Q4")
    workbook.save(path)


def create_responses(path):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Form Responses 1"
    sheet.append(SOURCE_HEADERS)
    sheet.append(
        [
            "2026-11-20",
            "upload-1",
            "Nguyễn Văn A",
            "Nam",
            "01/02/1990",
            "Giáo viên",
            "Hà Nội",
            "0123456789",
            "Tốt",
            "Người giới thiệu A",
            "0987654321",
            "Online",
            "01/03/2026",
            "GH 2.18",
            "Zalo-A",
        ]
    )
    sheet.append(
        [
            "2026-11-21",
            "upload-2",
            "Nguyễn Văn B",
            "Nữ",
            "02/03/1991",
            "Nhân viên",
            "Huế",
            "0123456790",
            "Tốt",
            "Người giới thiệu B",
            None,
            "Online",
            None,
            "GH-B",
            None,
        ]
    )
    sheet.append(
        [
            "2026-11-22",
            "upload-3",
            "Trần Văn C",
            "Nam",
            "03/04/1992",
            "Nhân viên",
            "Đà Nẵng",
            "0123456791",
            "Tốt",
            "Người giới thiệu C",
            "0987654322",
            "Online",
            "03/04/2026",
            "GH-C",
            "Zalo-C",
        ]
    )
    workbook.save(path)


def create_placeholder_template(path):
    create_template(path)
    workbook = load_workbook(path)
    for sheet in workbook.worksheets:
        sheet.title = sheet.title.replace("2.18", "1.xx")
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    cell.value = cell.value.replace("2.18", "1.xx")
                    cell.value = cell.value.replace("2.xx", "1.xx")
    workbook.save(path)
    workbook.close()


def generate_sample_workbook(root):
    template = root / "2.xx.DS Phân công - ddmmyyy.xlsx"
    responses = root / "LỚP TRUNG CẤP DƯỠNG SINH KHOÁ 2.19 (Responses).xlsx"
    image_folder = root / "anh"
    image_folder.mkdir()
    output = root / "generated.xlsx"
    create_template(template)
    create_responses(responses)
    Image.new("RGB", (100, 100), "red").save(
        image_folder / "1.NguyenVanA.png"
    )
    Image.new("RGB", (200, 50), "blue").save(
        image_folder / "3.NguyenVanC.png"
    )
    create_workbook(template, responses, image_folder, output)
    return output


class EnrollmentWorkbookTests(unittest.TestCase):
    def test_build_output_path_uses_ddmmyyyy(self):
        template = Path("2.xx.DS Phân công - ddmmyyy.xlsx")

        output = build_output_path(
            template, date(2026, 11, 21), course_id="2.18"
        )

        self.assertEqual(
            output.name,
            "2.18.DS Phân công - 21112026.xlsx",
        )

    def test_build_output_path_replaces_one_level_placeholder(self):
        template = Path("1.xx.DS Phân công - ddmmyyy.xlsx")

        output = build_output_path(
            template, date(2026, 11, 21), course_id="1.53"
        )

        self.assertEqual(
            output.name,
            "1.53.DS Phân công - 21112026.xlsx",
        )

    def test_generates_from_one_level_template_without_gh_source_column(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            template = root / "1.xx.DS Phân công - ddmmyyy.xlsx"
            original_responses = root / "original-responses.xlsx"
            responses = root / "LỚP SƠ CẤP KHOÁ 1.53 (Responses).xlsx"
            image_folder = root / "anh"
            image_folder.mkdir()
            create_placeholder_template(template)
            create_responses(original_responses)

            source_workbook = load_workbook(original_responses)
            source_workbook.active.delete_cols(SOURCE_HEADERS.index("GH") + 1)
            source_workbook.save(responses)
            source_workbook.close()

            output = build_output_path(template, course_id="1.53")
            create_workbook(template, responses, image_folder, output)

            workbook = load_workbook(output, data_only=False)
            self.assertEqual(
                workbook.sheetnames,
                [
                    "Form Responses_1.53",
                    "DanhSach_HV_1.53",
                    "DanhSach_HV_1.53_GH",
                    "DSHV_DiemDanh_1.53",
                ],
            )
            self.assertEqual(
                workbook.worksheets[1]["A1"].value,
                "Danh sách học viên khóa 1.53",
            )
            self.assertIsNone(workbook.worksheets[0]["N2"].value)
            self.assertIsNone(workbook.worksheets[1]["N3"].value)
            self.assertIsNone(workbook.worksheets[3]["M2"].value)
            self.assertEqual(workbook.worksheets[0]["B2"].value, "Nguyễn Văn A")
            workbook.close()

    def test_missing_required_source_column_still_fails(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            template = root / "2.xx.DS Phân công - ddmmyyy.xlsx"
            responses = root / "LỚP TRUNG CẤP KHOÁ 2.19 (Responses).xlsx"
            image_folder = root / "anh"
            image_folder.mkdir()
            create_template(template)
            create_responses(responses)

            source_workbook = load_workbook(responses)
            source_workbook.active.delete_cols(
                SOURCE_HEADERS.index("HỌ và TÊN") + 1
            )
            source_workbook.save(responses)
            source_workbook.close()

            with self.assertRaisesRegex(ValueError, "HỌ và TÊN"):
                create_workbook(template, responses, image_folder)

    def test_generates_four_sheets_with_in_cell_photos_and_formatting(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            output = generate_sample_workbook(root)

            workbook = load_workbook(output, data_only=False)
            self.assertEqual(
                workbook.sheetnames,
                [
                    "Form Responses_2.19",
                    "DanhSach_HV_2.19",
                    "DanhSach_HV_2.19_GH",
                    "DSHV_DiemDanh_2.19",
                ],
            )

            response_sheet = workbook.worksheets[0]
            self.assertEqual(response_sheet["B2"].value, "Nguyễn Văn A")
            self.assertEqual(response_sheet["B3"].value, "Nguyễn Văn B")
            self.assertEqual(response_sheet["B4"].value, "Trần Văn C")
            self.assertEqual(response_sheet["N2"].value, "GH 2.18")
            self.assertIsNone(response_sheet["M3"].value)
            self.assertEqual(response_sheet["A2"].fill.fgColor.rgb, "FFFF0000")
            self.assertEqual(response_sheet.column_dimensions["M"].width, 14)
            self.assertEqual(response_sheet.tables["Form_Responses"].ref, "A1:O4")
            self.assertIsNone(response_sheet["O3"].value)

            for sheet in workbook.worksheets[1:3]:
                self.assertEqual(
                    sheet["A1"].value,
                    "Danh sách học viên khóa 2.19",
                )
                self.assertEqual(sheet["B3"].value, "Nguyễn Văn A")
                self.assertEqual(sheet["B4"].value, "Nguyễn Văn B")
                self.assertEqual(sheet["B5"].value, "Trần Văn C")
                self.assertTrue(sheet["M3"].value.startswith("="))
                self.assertTrue(sheet["M5"].value.startswith("="))
                self.assertIsNone(sheet["B6"].value)
                self.assertTrue(sheet.column_dimensions["E"].hidden)
                self.assertEqual(sheet["A3"].fill.fgColor.rgb, "FFFF0000")
                self.assertEqual(sheet["N3"].value, "GH 2.18")
                self.assertIsNone(sheet["O4"].value)

            attendance_sheet = workbook.worksheets[3]
            self.assertEqual(attendance_sheet["B2"].value, "Nguyễn Văn A")
            self.assertEqual(attendance_sheet["B4"].value, "Trần Văn C")
            self.assertIsNone(attendance_sheet["O2"].value)
            self.assertIsNone(attendance_sheet["O3"].value)
            self.assertIsNone(attendance_sheet["O4"].value)
            self.assertEqual(attendance_sheet.tables["Form_Responses4"].ref, "A1:Q4")
            workbook.close()

            image_media = get_cell_image_media(
                output, {"Form Responses_2.19": {"M2", "M4"}}
            )
            with ZipFile(output) as archive:
                self.assertIsNone(archive.testzip())
                expected_image_sizes = {"M2": (100, 100), "M4": (200, 50)}
                for cell, size in expected_image_sizes.items():
                    media_path = image_media[("Form Responses_2.19", cell)]
                    with Image.open(BytesIO(archive.read(media_path))) as image:
                        self.assertEqual(image.size, size)
                for part_name in archive.namelist():
                    if not part_name.startswith("xl/drawings/") or not part_name.endswith(
                        ".xml"
                    ):
                        continue
                    drawing = ElementTree.fromstring(archive.read(part_name))
                    self.assertFalse(
                        drawing.findall(
                            ".//{http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing}pic"
                        )
                    )

    @unittest.skipUnless(
        EXCEL_COM_AVAILABLE, "requires Windows, pywin32, and desktop Excel"
    )
    def test_excel_recognizes_native_cell_pictures(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = generate_sample_workbook(Path(temporary_directory))
            from win32com.client import DispatchEx

            excel = DispatchEx("Excel.Application")
            try:
                excel.Visible = False
                excel.DisplayAlerts = False
                excel_book = excel.Workbooks.Open(str(output), 0, True)
                try:
                    excel_sheet = excel_book.Worksheets.Item(
                        "Form Responses_2.19"
                    )
                    self.assertEqual(excel_sheet.Range("M2").Formula, "Picture")
                    self.assertNotEqual(
                        excel_sheet.Range("M3").Formula, "Picture"
                    )
                    self.assertEqual(excel_sheet.Range("M4").Formula, "Picture")
                    self.assertEqual(excel_sheet.Shapes.Count, 0)
                finally:
                    excel_book.Close(False)
            finally:
                excel.Quit()


if __name__ == "__main__":
    unittest.main()
