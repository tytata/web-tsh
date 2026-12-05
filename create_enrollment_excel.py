#!/usr/bin/env python3
"""Build a formatted student roster from the course response workbook."""

from __future__ import annotations

import argparse
import posixpath
import re
import sys
import unicodedata
from copy import copy
from datetime import date
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile

try:
    from PIL import Image
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter
    from openpyxl.utils.cell import range_boundaries
except ImportError:
    print(
        "Thiếu thư viện cần thiết. Hãy cài dependencies bằng lệnh: "
        "python -m pip install -r requirements.txt",
        file=sys.stderr,
    )
    raise SystemExit(1)


TEMPLATE_NAME = "2.xx.DS Phân công GH mở LX học viên Trung cấp Online - ddmmyyy.xlsx"
RESPONSES_NAME = (
    "LỚP TRUNG CẤP DƯỠNG SINH TRƯỜNG SINH HỌC KHOÁ 2.18 (Responses).xlsx"
)
IMAGE_FOLDER_NAME = "anh"
IMAGE_HEADER = "Ảnh"
IMAGE_ROW_HEIGHT = 78
COURSE_ID_PLACEHOLDER_PATTERN = re.compile(
    r"(?<![\d.])\d+\.xx(?![A-Za-z0-9])",
    flags=re.IGNORECASE,
)

SOURCE_HEADER_ALIASES = {
    "HỌ và TÊN": ("HỌ và TÊN",),
    "GIỚI TÍNH": ("GIỚI TÍNH",),
    "NGÀY SINH": ("NGÀY/THÁNG/NĂM SINH", "NGÀY SINH"),
    "Nghề Nghiệp": ("Nghề Nghiệp",),
    "NƠI Ở HIỆN NAY": ("NƠI Ở HIỆN NAY",),
    "SỐ ĐIỆN THOẠI": ("SỐ ĐIỆN THOẠI",),
    "TÌNH TRẠNG SỨC KHỎE HIỆN TẠI": ("TÌNH TRẠNG SỨC KHỎE HIỆN TẠI",),
    "NGƯỜI GIỚI THIỆU": ("NGƯỜI GIỚI THIỆU",),
    "SỐ ĐIỆN THOẠI NGƯỜI GIỚI THIỆU": (
        "SỐ ĐIỆN THOẠI NGƯỜI GIỚI THIỆU",
    ),
    "ĐÃ HỌC LỚP SƠ CẤP Ở ĐÂU?": ("ĐÃ HỌC LỚP SƠ CẤP Ở ĐÂU?",),
    "NGÀY HỌC LỚP ĐÃ HỌC LỚP SƠ CẤP?\nví dụ: ngày học sơ cấp ngày 18 tháng 12 năm 2024 thì điền: 18/12/2024": (
        "NGÀY HỌC LỚP ĐÃ HỌC LỚP SƠ CẤP?",
    ),
    "GH": ("GH",),
    "ZALO": ("ZALO",),
}

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".gif"}
IMAGE_PACKAGE_NAMESPACES = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "office_rel": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "package_rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "content_type": "http://schemas.openxmlformats.org/package/2006/content-types",
    "rich_value": "http://schemas.microsoft.com/office/spreadsheetml/2017/richdata",
    "rich_value_rel": "http://schemas.microsoft.com/office/spreadsheetml/2022/richvaluerel",
    "rich_value_types": "http://schemas.microsoft.com/office/spreadsheetml/2017/richdata2",
    "calc_features": "http://schemas.microsoft.com/office/spreadsheetml/2018/calcfeatures",
    "spreadsheet_drawing": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
}


def normalize_header(value: object) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return re.sub(r"\s+", " ", text).strip()


def find_source_columns(
    source_sheet, target_headers: list[str]
) -> dict[str, int | None]:
    source_headers = {
        normalize_header(source_sheet.cell(1, column).value): column
        for column in range(1, source_sheet.max_column + 1)
        if source_sheet.cell(1, column).value is not None
    }
    columns: dict[str, int] = {}

    for target_header in target_headers:
        if target_header == "STT":
            continue
        aliases = SOURCE_HEADER_ALIASES.get(target_header, (target_header,))
        matched_column = None
        for alias in aliases:
            normalized_alias = normalize_header(alias)
            for source_header, column in source_headers.items():
                if source_header == normalized_alias or source_header.startswith(
                    normalized_alias
                ):
                    matched_column = column
                    break
            if matched_column is not None:
                break
        if matched_column is None:
            if normalize_header(target_header) == normalize_header("GH"):
                columns[target_header] = None
                continue
            raise ValueError(
                f"Sheet '{source_sheet.title}' is missing a source column "
                f"for '{target_header}'."
            )
        columns[target_header] = matched_column

    return columns


def find_images(image_folder: Path) -> dict[int, Path]:
    images: dict[int, Path] = {}
    for path in sorted(image_folder.iterdir()):
        if not path.is_file() or path.suffix.casefold() not in IMAGE_EXTENSIONS:
            continue
        match = re.match(r"^(\d+)(?:[._ -]|$)", path.name)
        if not match:
            print("Warning: ignoring image without a leading number.")
            continue
        number = int(match.group(1))
        if number in images:
            raise ValueError(
                f"More than one image starts with number {number}."
            )
        images[number] = path
    return images


def collect_response_rows(
    source_sheet, source_columns: dict[str, int | None]
) -> list[dict]:
    rows = []
    for row_number in range(2, source_sheet.max_row + 1):
        values = {
            header: (
                source_sheet.cell(row_number, column).value
                if column is not None
                else None
            )
            for header, column in source_columns.items()
        }
        if any(value is not None and value != "" for value in values.values()):
            rows.append(values)
    return rows


def safe_sheet_title(title: str, used_titles: set[str]) -> str:
    cleaned = re.sub(r"[\\/*?:\[\]]", "_", title).strip("'") or "Response"
    cleaned = cleaned[:31]
    candidate = cleaned
    suffix = 2
    while candidate.casefold() in used_titles:
        ending = f"_{suffix}"
        candidate = f"{cleaned[:31 - len(ending)]}{ending}"
        suffix += 1
    used_titles.add(candidate.casefold())
    return candidate


def xml_name(namespace: str, local_name: str) -> str:
    return f"{{{IMAGE_PACKAGE_NAMESPACES[namespace]}}}{local_name}"


def register_xml_namespaces(xml: bytes | None = None, default_namespace: str | None = None) -> dict[str, str]:
    declarations: dict[str, str] = {}
    if xml is not None:
        opening_tag = re.search(rb"<[A-Za-z_][^>]*>", xml)
        if opening_tag:
            for prefix, uri in re.findall(
                rb"\sxmlns(?::([A-Za-z_][\w.-]*))?=[\"']([^\"']+)[\"']",
                opening_tag.group(0),
            ):
                prefix_text = prefix.decode("ascii") if prefix else ""
                uri_text = uri.decode("ascii")
                declarations[prefix_text] = uri_text
                if not re.fullmatch(r"ns\d+", prefix_text):
                    ElementTree.register_namespace(prefix_text, uri_text)

    prefixes = {
        "r": IMAGE_PACKAGE_NAMESPACES["office_rel"],
        "pr": IMAGE_PACKAGE_NAMESPACES["package_rel"],
        "xlrd": IMAGE_PACKAGE_NAMESPACES["rich_value"],
        "rvr": IMAGE_PACKAGE_NAMESPACES["rich_value_rel"],
        "rv2": IMAGE_PACKAGE_NAMESPACES["rich_value_types"],
        "xcalcf": IMAGE_PACKAGE_NAMESPACES["calc_features"],
        "ct": IMAGE_PACKAGE_NAMESPACES["content_type"],
        "xdr": IMAGE_PACKAGE_NAMESPACES["spreadsheet_drawing"],
    }
    for prefix, uri in prefixes.items():
        ElementTree.register_namespace(prefix, uri)

    if default_namespace is not None:
        ElementTree.register_namespace("", default_namespace)
    elif "" in declarations:
        ElementTree.register_namespace("", declarations[""])
    return declarations


def serialize_xml(
    root, original_xml: bytes | None = None, default_namespace: str | None = None
) -> bytes:
    declarations = register_xml_namespaces(original_xml, default_namespace)
    serialized = ElementTree.tostring(
        root, encoding="utf-8", xml_declaration=True
    )
    if original_xml is None:
        return serialized

    opening_tag = re.search(rb"<[A-Za-z_][^>]*>", serialized)
    if opening_tag is None:
        return serialized
    start = opening_tag.start()
    end = opening_tag.end()
    output_tag = opening_tag.group(0)
    for prefix, uri in declarations.items():
        name = b"xmlns" + (b":" + prefix.encode("ascii") if prefix else b"")
        if re.search(rb"\s" + re.escape(name) + rb"=", output_tag):
            continue
        declaration = (
            b" "
            + name
            + b'="'
            + uri.encode("ascii").replace(b"&", b"&amp;").replace(b'"', b"&quot;")
            + b'"'
        )
        output_tag = output_tag[:-1] + declaration + b">"
    return serialized[:start] + output_tag + serialized[end:]


def worksheet_paths_from_archive(archive: ZipFile) -> dict[str, str]:
    namespaces = IMAGE_PACKAGE_NAMESPACES
    workbook_xml = ElementTree.fromstring(archive.read("xl/workbook.xml"))
    workbook_relationships = ElementTree.fromstring(
        archive.read("xl/_rels/workbook.xml.rels")
    )
    targets = {
        relationship.attrib["Id"]: relationship.attrib["Target"]
        for relationship in workbook_relationships.findall(
            "package_rel:Relationship", namespaces
        )
    }
    paths = {}
    for sheet in workbook_xml.findall("main:sheets/main:sheet", namespaces):
        relation_id = sheet.attrib[f"{{{namespaces['office_rel']}}}id"]
        target = targets.get(relation_id)
        if target is None:
            raise RuntimeError(
                f"Missing worksheet relationship for '{sheet.attrib['name']}'."
            )
        paths[sheet.attrib["name"]] = (
            target.lstrip("/")
            if target.startswith("/")
            else posixpath.normpath(posixpath.join("xl", target))
        )
    return paths


def next_relationship_id(relationships) -> str:
    used_ids = {
        relationship.attrib.get("Id", "")
        for relationship in relationships.findall(
            "package_rel:Relationship", IMAGE_PACKAGE_NAMESPACES
        )
    }
    index = 1
    while f"rId{index}" in used_ids:
        index += 1
    return f"rId{index}"


def get_cell_image_media(
    workbook_path: Path,
    expected_image_cells: dict[str, set[str]],
) -> dict[tuple[str, str], str]:
    namespaces = IMAGE_PACKAGE_NAMESPACES
    with ZipFile(workbook_path) as archive:
        worksheet_paths = worksheet_paths_from_archive(archive)
        metadata = ElementTree.fromstring(archive.read("xl/metadata.xml"))
        value_metadata = metadata.find("main:valueMetadata", namespaces)
        rich_values = ElementTree.fromstring(
            archive.read("xl/richData/rdrichvalue.xml")
        ).findall("rich_value:rv", namespaces)
        rich_value_relationships = ElementTree.fromstring(
            archive.read("xl/richData/richValueRel.xml")
        ).findall("rich_value_rel:rel", namespaces)
        image_relationships = ElementTree.fromstring(
            archive.read("xl/richData/_rels/richValueRel.xml.rels")
        ).findall("package_rel:Relationship", namespaces)
        image_targets = {
            relationship.attrib["Id"]: relationship.attrib["Target"]
            for relationship in image_relationships
        }
        if value_metadata is None:
            raise RuntimeError("Workbook has no image value metadata.")

        media_by_cell: dict[tuple[str, str], str] = {}
        for sheet_name, expected_cells in expected_image_cells.items():
            if not expected_cells:
                continue
            worksheet_path = worksheet_paths.get(sheet_name)
            if worksheet_path is None:
                raise RuntimeError(
                    f"Could not locate worksheet data for '{sheet_name}'."
                )
            worksheet = ElementTree.fromstring(archive.read(worksheet_path))
            for cell in worksheet.findall(".//main:c", namespaces):
                cell_reference = cell.attrib["r"].upper()
                if cell_reference not in expected_cells:
                    continue
                metadata_index = int(cell.attrib.get("vm", "0")) - 1
                if not 0 <= metadata_index < len(value_metadata):
                    raise RuntimeError(
                        f"Missing image metadata for '{sheet_name}'!"
                        f"{cell_reference}."
                    )
                metadata_reference = value_metadata[metadata_index].find(
                    "main:rc[@t='1']", namespaces
                )
                if metadata_reference is None:
                    raise RuntimeError(
                        f"Missing rich-value reference for '{sheet_name}'!"
                        f"{cell_reference}."
                    )
                rich_value_index = int(metadata_reference.attrib["v"])
                if not 0 <= rich_value_index < len(rich_values):
                    raise RuntimeError(
                        f"Invalid rich-value index for '{sheet_name}'!"
                        f"{cell_reference}."
                    )
                rich_value_reference = rich_values[rich_value_index].find(
                    "rich_value:v", namespaces
                )
                if rich_value_reference is None:
                    raise RuntimeError(
                        f"Missing image relationship index for '{sheet_name}'!"
                        f"{cell_reference}."
                    )
                relationship_index = int(rich_value_reference.text)
                if not 0 <= relationship_index < len(rich_value_relationships):
                    raise RuntimeError(
                        f"Invalid image relationship for '{sheet_name}'!"
                        f"{cell_reference}."
                    )
                relationship_id = rich_value_relationships[
                    relationship_index
                ].attrib[f"{{{namespaces['office_rel']}}}id"]
                target = image_targets.get(relationship_id)
                if target is None:
                    raise RuntimeError(
                        f"Missing embedded image for '{sheet_name}'!"
                        f"{cell_reference}."
                    )
                media_path = posixpath.normpath(
                    posixpath.join("xl/richData", target)
                )
                if media_path not in archive.namelist():
                    raise RuntimeError(
                        f"Embedded image asset '{media_path}' was not found."
                    )
                media_by_cell[(sheet_name, cell_reference)] = media_path

        expected_keys = {
            (sheet_name, cell.upper())
            for sheet_name, cells in expected_image_cells.items()
            for cell in cells
        }
        if set(media_by_cell) != expected_keys:
            raise RuntimeError(
                "Could not map every in-cell photo to its embedded image asset."
            )
        return media_by_cell


def add_workbook_relationship(relationships, relationship_type: str, target: str) -> None:
    for relationship in relationships.findall(
        "package_rel:Relationship", IMAGE_PACKAGE_NAMESPACES
    ):
        if relationship.attrib.get("Type") == relationship_type:
            if relationship.attrib.get("Target") != target:
                raise RuntimeError(
                    f"Workbook relationship for '{target}' already exists "
                    "with a different target."
                )
            return
    relationship = ElementTree.SubElement(
        relationships,
        xml_name("package_rel", "Relationship"),
        {
            "Id": next_relationship_id(relationships),
            "Type": relationship_type,
            "Target": target,
        },
    )


def add_content_type_override(content_types, part_name: str, content_type: str) -> None:
    for override in content_types.findall(
        "content_type:Override", IMAGE_PACKAGE_NAMESPACES
    ):
        if override.attrib.get("PartName") == part_name:
            if override.attrib.get("ContentType") != content_type:
                raise RuntimeError(
                    f"Unexpected content type for workbook part '{part_name}'."
                )
            return
    ElementTree.SubElement(
        content_types,
        xml_name("content_type", "Override"),
        {"PartName": part_name, "ContentType": content_type},
    )


def add_png_content_type(content_types) -> None:
    for default in content_types.findall(
        "content_type:Default", IMAGE_PACKAGE_NAMESPACES
    ):
        if default.attrib.get("Extension", "").casefold() == "png":
            if default.attrib.get("ContentType") != "image/png":
                raise RuntimeError("Workbook defines an unexpected PNG content type.")
            return
    ElementTree.SubElement(
        content_types,
        xml_name("content_type", "Default"),
        {"Extension": "png", "ContentType": "image/png"},
    )


def set_image_cell_value(worksheet, cell_reference: str, metadata_index: int) -> None:
    match = re.fullmatch(r"([A-Z]+)([1-9]\d*)", cell_reference.upper())
    if match is None:
        raise ValueError(f"Invalid image cell reference '{cell_reference}'.")
    column_number = 0
    for character in match.group(1):
        column_number = column_number * 26 + ord(character) - ord("A") + 1
    row_number = int(match.group(2))
    namespaces = IMAGE_PACKAGE_NAMESPACES
    sheet_data = worksheet.find("main:sheetData", namespaces)
    if sheet_data is None:
        raise RuntimeError("Worksheet has no sheetData section.")

    row = next(
        (
            candidate
            for candidate in sheet_data.findall("main:row", namespaces)
            if int(candidate.attrib.get("r", "0")) == row_number
        ),
        None,
    )
    if row is None:
        row = ElementTree.Element(
            xml_name("main", "row"), {"r": str(row_number)}
        )
        insert_at = next(
            (
                index
                for index, candidate in enumerate(
                    sheet_data.findall("main:row", namespaces)
                )
                if int(candidate.attrib.get("r", "0")) > row_number
            ),
            len(sheet_data),
        )
        sheet_data.insert(insert_at, row)

    cell = next(
        (
            candidate
            for candidate in row.findall("main:c", namespaces)
            if candidate.attrib.get("r", "").upper() == cell_reference.upper()
        ),
        None,
    )
    if cell is None:
        cell = ElementTree.Element(
            xml_name("main", "c"), {"r": cell_reference.upper()}
        )
        insert_at = len(row)
        for index, candidate in enumerate(row):
            if candidate.tag != xml_name("main", "c"):
                insert_at = index
                break
            candidate_reference = re.match(
                r"([A-Z]+)", candidate.attrib.get("r", "").upper()
            )
            if candidate_reference:
                candidate_column = 0
                for character in candidate_reference.group(1):
                    candidate_column = (
                        candidate_column * 26 + ord(character) - ord("A") + 1
                    )
                if candidate_column > column_number:
                    insert_at = index
                    break
        row.insert(insert_at, cell)

    cell.attrib["t"] = "e"
    cell.attrib["vm"] = str(metadata_index + 1)
    for child in list(cell):
        cell.remove(child)
    ElementTree.SubElement(cell, xml_name("main", "v")).text = "#VALUE!"


def add_rich_value_type_part() -> bytes:
    namespace = IMAGE_PACKAGE_NAMESPACES["rich_value_types"]
    markup_namespace = "http://schemas.openxmlformats.org/markup-compatibility/2006"
    ElementTree.register_namespace("", namespace)
    ElementTree.register_namespace("mc", markup_namespace)
    ElementTree.register_namespace("x", IMAGE_PACKAGE_NAMESPACES["main"])
    root = ElementTree.Element(
        f"{{{namespace}}}rvTypesInfo",
        {f"{{{markup_namespace}}}Ignorable": "x"},
    )
    global_element = ElementTree.SubElement(root, f"{{{namespace}}}global")
    key_flags = ElementTree.SubElement(global_element, f"{{{namespace}}}keyFlags")
    flags = {
        "_Self": ("ExcludeFromFile", "ExcludeFromCalcComparison"),
        "_DisplayString": ("ExcludeFromCalcComparison",),
        "_Flags": ("ExcludeFromCalcComparison",),
        "_Format": ("ExcludeFromCalcComparison",),
        "_SubLabel": ("ExcludeFromCalcComparison",),
        "_Attribution": ("ExcludeFromCalcComparison",),
        "_Icon": ("ExcludeFromCalcComparison",),
        "_Display": ("ExcludeFromCalcComparison",),
        "_CanonicalPropertyNames": ("ExcludeFromCalcComparison",),
        "_ClassificationId": ("ExcludeFromCalcComparison",),
    }
    for key_name, flag_names in flags.items():
        key = ElementTree.SubElement(
            key_flags, f"{{{namespace}}}key", {"name": key_name}
        )
        for flag_name in flag_names:
            ElementTree.SubElement(
                key,
                f"{{{namespace}}}flag",
                {
                    "name": flag_name,
                    "value": "1",
                },
            )
    serialized = ElementTree.tostring(
        root, encoding="utf-8", xml_declaration=True
    )
    serialized = serialized.replace(
        b' mc:Ignorable="x"',
        b' xmlns:x="'
        + IMAGE_PACKAGE_NAMESPACES["main"].encode("ascii")
        + b'" mc:Ignorable="x"',
        1,
    )
    return serialized


def build_rich_image_parts(media_paths: list[str]) -> dict[str, bytes]:
    namespaces = IMAGE_PACKAGE_NAMESPACES
    main = namespaces["main"]
    rich_value = namespaces["rich_value"]
    rich_value_rel = namespaces["rich_value_rel"]
    package_rel = namespaces["package_rel"]
    office_rel = namespaces["office_rel"]
    image_count = len(media_paths)

    metadata = ElementTree.Element(f"{{{main}}}metadata")
    metadata_types = ElementTree.SubElement(
        metadata, f"{{{main}}}metadataTypes", {"count": "1"}
    )
    ElementTree.SubElement(
        metadata_types,
        f"{{{main}}}metadataType",
        {
            "name": "XLRICHVALUE",
            "minSupportedVersion": "120000",
            "copy": "1",
            "pasteAll": "1",
            "pasteValues": "1",
            "merge": "1",
            "splitFirst": "1",
            "rowColShift": "1",
            "clearFormats": "1",
            "clearComments": "1",
            "assign": "1",
            "coerce": "1",
        },
    )
    future_metadata = ElementTree.SubElement(
        metadata,
        f"{{{main}}}futureMetadata",
        {"name": "XLRICHVALUE", "count": str(image_count)},
    )
    value_metadata = ElementTree.SubElement(
        metadata, f"{{{main}}}valueMetadata", {"count": str(image_count)}
    )
    for index in range(image_count):
        book = ElementTree.SubElement(future_metadata, f"{{{main}}}bk")
        extension_list = ElementTree.SubElement(book, f"{{{main}}}extLst")
        extension = ElementTree.SubElement(
            extension_list,
            f"{{{main}}}ext",
            {"uri": "{3e2802c4-a4d2-4d8b-9148-e3be6c30e623}"},
        )
        ElementTree.SubElement(
            extension, f"{{{rich_value}}}rvb", {"i": str(index)}
        )
        metadata_book = ElementTree.SubElement(value_metadata, f"{{{main}}}bk")
        ElementTree.SubElement(
            metadata_book,
            f"{{{main}}}rc",
            {"t": "1", "v": str(index)},
        )

    structures = ElementTree.Element(
        f"{{{rich_value}}}rvStructures", {"count": "1"}
    )
    local_image = ElementTree.SubElement(
        structures, f"{{{rich_value}}}s", {"t": "_localImage"}
    )
    for name, value_type in (
        ("_rvRel:LocalImageIdentifier", "i"),
        ("CalcOrigin", "i"),
        ("Text", "s"),
    ):
        ElementTree.SubElement(
            local_image, f"{{{rich_value}}}k", {"n": name, "t": value_type}
        )

    rich_values = ElementTree.Element(
        f"{{{rich_value}}}rvData", {"count": str(image_count)}
    )
    relationships = ElementTree.Element(f"{{{rich_value_rel}}}richValueRels")
    relationship_parts = ElementTree.Element(
        f"{{{package_rel}}}Relationships"
    )
    for index, media_path in enumerate(media_paths):
        rich_value_entry = ElementTree.SubElement(
            rich_values, f"{{{rich_value}}}rv", {"s": "0"}
        )
        for value in (str(index), "5", "Picture"):
            ElementTree.SubElement(
                rich_value_entry, f"{{{rich_value}}}v"
            ).text = value
        relationship_id = f"rId{index + 1}"
        ElementTree.SubElement(
            relationships,
            f"{{{rich_value_rel}}}rel",
            {f"{{{office_rel}}}id": relationship_id},
        )
        ElementTree.SubElement(
            relationship_parts,
            f"{{{package_rel}}}Relationship",
            {
                "Id": relationship_id,
                "Type": f"{office_rel}/image",
                "Target": f"../media/{Path(media_path).name}",
            },
        )

    parts = {
        "xl/metadata.xml": serialize_xml(metadata, default_namespace=main),
        "xl/richData/richValueRel.xml": serialize_xml(
            relationships, default_namespace=rich_value_rel
        ),
        "xl/richData/rdrichvalue.xml": serialize_xml(
            rich_values, default_namespace=rich_value
        ),
        "xl/richData/rdrichvaluestructure.xml": serialize_xml(
            structures, default_namespace=rich_value
        ),
        "xl/richData/rdRichValueTypes.xml": add_rich_value_type_part(),
        "xl/richData/_rels/richValueRel.xml.rels": serialize_xml(
            relationship_parts, default_namespace=package_rel
        ),
    }
    return parts


def add_rich_value_workbook_parts(
    parts: dict[str, bytes], workbook_path: Path
) -> None:
    namespaces = IMAGE_PACKAGE_NAMESPACES
    workbook_relationships_path = "xl/_rels/workbook.xml.rels"
    content_types_path = "[Content_Types].xml"
    workbook_part_path = "xl/workbook.xml"
    with ZipFile(workbook_path) as archive:
        relationships_xml = archive.read(workbook_relationships_path)
        content_types_xml = archive.read(content_types_path)
        workbook_xml = archive.read(workbook_part_path)

    relationships = ElementTree.fromstring(relationships_xml)
    relationship_specs = (
        (
            "http://schemas.openxmlformats.org/officeDocument/2006/relationships/sheetMetadata",
            "metadata.xml",
        ),
        (
            "http://schemas.microsoft.com/office/2017/06/relationships/rdRichValueTypes",
            "richData/rdRichValueTypes.xml",
        ),
        (
            "http://schemas.microsoft.com/office/2017/06/relationships/rdRichValueStructure",
            "richData/rdrichvaluestructure.xml",
        ),
        (
            "http://schemas.microsoft.com/office/2017/06/relationships/rdRichValue",
            "richData/rdrichvalue.xml",
        ),
        (
            "http://schemas.microsoft.com/office/2022/10/relationships/richValueRel",
            "richData/richValueRel.xml",
        ),
    )
    for relationship_type, target in relationship_specs:
        add_workbook_relationship(relationships, relationship_type, target)
    parts[workbook_relationships_path] = serialize_xml(
        relationships, relationships_xml
    )

    content_types = ElementTree.fromstring(content_types_xml)
    add_png_content_type(content_types)
    for part_name, content_type in (
        (
            "/xl/metadata.xml",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheetMetadata+xml",
        ),
        (
            "/xl/richData/richValueRel.xml",
            "application/vnd.ms-excel.richvaluerel+xml",
        ),
        (
            "/xl/richData/rdrichvalue.xml",
            "application/vnd.ms-excel.rdrichvalue+xml",
        ),
        (
            "/xl/richData/rdrichvaluestructure.xml",
            "application/vnd.ms-excel.rdrichvaluestructure+xml",
        ),
        (
            "/xl/richData/rdRichValueTypes.xml",
            "application/vnd.ms-excel.rdrichvaluetypes+xml",
        ),
    ):
        add_content_type_override(content_types, part_name, content_type)
    parts[content_types_path] = serialize_xml(
        content_types, content_types_xml
    )

    workbook = ElementTree.fromstring(workbook_xml)
    extension_list = workbook.find("main:extLst", namespaces)
    if extension_list is None:
        extension_list = ElementTree.SubElement(
            workbook, xml_name("main", "extLst")
        )
    feature_extension = next(
        (
            extension
            for extension in extension_list.findall("main:ext", namespaces)
            if extension.attrib.get("uri")
            == "{B58B0392-4F1F-4190-BB64-5DF3571DCE5F}"
        ),
        None,
    )
    if feature_extension is None:
        feature_extension = ElementTree.SubElement(
            extension_list,
            xml_name("main", "ext"),
            {"uri": "{B58B0392-4F1F-4190-BB64-5DF3571DCE5F}"},
        )
    calc_features = feature_extension.find(
        "calc_features:calcFeatures", namespaces
    )
    if calc_features is None:
        calc_features = ElementTree.SubElement(
            feature_extension, xml_name("calc_features", "calcFeatures")
        )
    if not any(
        feature.attrib.get("name") == "microsoft.com:RD"
        for feature in calc_features.findall(
            "calc_features:feature", namespaces
        )
    ):
        ElementTree.SubElement(
            calc_features,
            xml_name("calc_features", "feature"),
            {"name": "microsoft.com:RD"},
        )
    parts[workbook_part_path] = serialize_xml(workbook, workbook_xml)


def place_images_in_cell(
    workbook_path: Path, expected_image_sources: dict[str, dict[str, Path]]
) -> None:
    image_entries = [
        (sheet_name, cell.upper(), source_path)
        for sheet_name, sources in expected_image_sources.items()
        for cell, source_path in sources.items()
    ]
    if not image_entries:
        return

    image_entries.sort(key=lambda entry: (entry[0], entry[1]))
    image_bytes: dict[str, bytes] = {}
    dimensions_by_cell = {}
    with ZipFile(workbook_path) as source_archive:
        source_names = set(source_archive.namelist())
    media_paths = []
    media_index = 1
    for sheet_name, cell_reference, source_path in image_entries:
        media_path = f"xl/media/cell_image_{media_index}.png"
        while media_path in source_names:
            media_index += 1
            media_path = f"xl/media/cell_image_{media_index}.png"
        media_index += 1
        media_paths.append(media_path)
        try:
            with Image.open(source_path) as source_image:
                dimensions_by_cell[(sheet_name, cell_reference)] = source_image.size
                mode = (
                    "RGBA"
                    if "A" in source_image.getbands()
                    or "transparency" in source_image.info
                    else "RGB"
                )
                png_image = source_image.convert(mode)
                png_bytes = BytesIO()
                png_image.save(png_bytes, format="PNG")
        except OSError as error:
            raise RuntimeError(
                f"Could not read the image for '{sheet_name}'!{cell_reference}."
            ) from error
        image_bytes[media_path] = png_bytes.getvalue()

    archive_path = workbook_path.with_name(
        f".{workbook_path.stem}.{uuid4().hex}.cell-images{workbook_path.suffix}"
    )
    try:
        with ZipFile(workbook_path) as source_archive:
            source_names = set(source_archive.namelist())
            if "xl/metadata.xml" in source_names or any(
                name.startswith("xl/richData/") for name in source_names
            ):
                raise RuntimeError(
                    "Workbook already contains rich-value metadata; "
                    "portable image placement cannot safely replace it."
                )

            parts = build_rich_image_parts(media_paths)
            add_rich_value_workbook_parts(parts, workbook_path)

            worksheet_paths = worksheet_paths_from_archive(source_archive)
            cell_metadata = {}
            for index, (sheet_name, cell_reference, _) in enumerate(image_entries):
                cell_metadata.setdefault(sheet_name, {})[cell_reference] = index
            for sheet_name, cell_values in cell_metadata.items():
                worksheet_path = worksheet_paths.get(sheet_name)
                if worksheet_path is None:
                    raise RuntimeError(
                        f"Could not locate worksheet data for '{sheet_name}'."
                    )
                original_xml = source_archive.read(worksheet_path)
                worksheet = ElementTree.fromstring(original_xml)
                for cell_reference, metadata_index in cell_values.items():
                    set_image_cell_value(
                        worksheet, cell_reference, metadata_index
                    )
                parts[worksheet_path] = serialize_xml(
                    worksheet, original_xml
                )

            with ZipFile(archive_path, "w", ZIP_DEFLATED) as updated_archive:
                for entry in source_archive.infolist():
                    data = parts.pop(entry.filename, None)
                    if data is None:
                        data = source_archive.read(entry.filename)
                    updated_archive.writestr(entry, data)
                for part_name, data in parts.items():
                    updated_archive.writestr(part_name, data)
                for media_path, data in image_bytes.items():
                    updated_archive.writestr(media_path, data)

        with ZipFile(archive_path) as updated_archive:
            corrupt_entry = updated_archive.testzip()
            if corrupt_entry:
                raise RuntimeError(
                    f"Workbook validation failed at '{corrupt_entry}'."
                )
            media_by_cell = get_cell_image_media(
                archive_path,
                {
                    sheet_name: set(cell_values)
                    for sheet_name, cell_values in cell_metadata.items()
                },
            )
            for (sheet_name, cell_reference), media_path in media_by_cell.items():
                with Image.open(
                    BytesIO(updated_archive.read(media_path))
                ) as embedded_image:
                    if embedded_image.size != dimensions_by_cell[
                        (sheet_name, cell_reference)
                    ]:
                        raise RuntimeError(
                            f"Full-resolution image validation failed for "
                            f"'{sheet_name}'!{cell_reference}: expected "
                            f"{dimensions_by_cell[(sheet_name, cell_reference)]}, "
                            f"got {embedded_image.size}."
                        )
            for part_name in updated_archive.namelist():
                if not part_name.startswith("xl/drawings/") or not part_name.endswith(
                    ".xml"
                ):
                    continue
                drawing = ElementTree.fromstring(
                    updated_archive.read(part_name)
                )
                if drawing.findall(
                    ".//xdr:pic", IMAGE_PACKAGE_NAMESPACES
                ):
                    raise RuntimeError(
                        f"Floating pictures remain in drawing part '{part_name}'."
                    )
        archive_path.replace(workbook_path)
    finally:
        if archive_path.exists():
            archive_path.unlink()


def extract_course_id(responses_path: Path) -> str:
    match = re.search(
        r"KHO[AÁ]\s*([0-9]+(?:\.[0-9]+)*)",
        responses_path.stem,
        flags=re.IGNORECASE,
    )
    if not match:
        raise ValueError(
            "Could not find a course identifier (for example, 'KHOÁ 2.18') "
            f"in the response filename: {responses_path.name}"
        )
    return match.group(1)


def find_template_course_id(workbook) -> str | None:
    pattern = re.compile(r"(?<![\d.])\d+\.\d+(?![\d.])")
    for sheet in workbook.worksheets:
        match = pattern.search(sheet.title)
        if match:
            return match.group(0)
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    match = pattern.search(cell.value)
                    if match:
                        return match.group(0)
    return None


def replace_course_id(text: str, template_course_id: str | None, course_id: str) -> str:
    text = COURSE_ID_PLACEHOLDER_PATTERN.sub(course_id, text)
    if not template_course_id or template_course_id == course_id:
        return text
    pattern = re.compile(rf"(?<![\d.]){re.escape(template_course_id)}(?![\d.])")
    return pattern.sub(course_id, text)


def build_output_path(
    template_path: Path,
    run_date: date | None = None,
    course_id: str | None = None,
) -> Path:
    run_date = run_date or date.today()
    template_name = template_path.name
    if course_id:
        template_name = COURSE_ID_PLACEHOLDER_PATTERN.sub(
            course_id, template_name, count=1
        )
    dated_name = re.sub(
        "ddmmyyy",
        run_date.strftime("%d%m%Y"),
        template_name,
        count=1,
        flags=re.IGNORECASE,
    )
    if dated_name == template_name:
        template_stem = Path(template_name).stem
        dated_name = f"{template_stem} - {run_date:%d%m%Y}{template_path.suffix}"
    return template_path.with_name(dated_name)


def find_header_row(sheet) -> int:
    for row_number in range(1, min(sheet.max_row, 5) + 1):
        if any(
            normalize_header(sheet.cell(row_number, column).value)
            == normalize_header("STT")
            for column in range(1, sheet.max_column + 1)
        ):
            return row_number
    raise ValueError(f"Sheet '{sheet.title}' does not contain an STT header.")


def resize_sheet_tables(sheet, header_row: int, student_count: int) -> None:
    for table in sheet.tables.values():
        table_range = table.ref
        min_col, min_row, max_col, _ = range_boundaries(table_range)
        last_row = header_row + student_count
        updated_range = (
            f"{get_column_letter(min_col)}{min_row}:"
            f"{get_column_letter(max_col)}{last_row}"
        )
        table.ref = updated_range
        if table.autoFilter is not None:
            table.autoFilter.ref = updated_range
    if sheet.auto_filter.ref:
        min_col, min_row, max_col, _ = range_boundaries(sheet.auto_filter.ref)
        last_row = header_row + student_count
        sheet.auto_filter.ref = (
            f"{get_column_letter(min_col)}{min_row}:"
            f"{get_column_letter(max_col)}{last_row}"
        )


def copy_row_style(sheet, source_row: int, target_row: int, max_column: int) -> None:
    for column in range(1, max_column + 1):
        source_cell = sheet.cell(source_row, column)
        target_cell = sheet.cell(target_row, column)
        if source_cell.has_style:
            target_cell._style = copy(source_cell._style)
        if source_cell.number_format:
            target_cell.number_format = source_cell.number_format
    source_dimension = sheet.row_dimensions[source_row]
    target_dimension = sheet.row_dimensions[target_row]
    target_dimension.height = source_dimension.height
    target_dimension.hidden = source_dimension.hidden
    target_dimension.outlineLevel = source_dimension.outlineLevel


def is_header(value: object, header: str) -> bool:
    return normalize_header(value) == normalize_header(header)


def create_workbook(
    template_path: Path,
    responses_path: Path,
    image_folder: Path,
    output_path: Path | None = None,
) -> None:
    for path in (template_path, responses_path):
        if not path.is_file():
            raise FileNotFoundError(f"Input workbook not found: {path}")
    if not image_folder.is_dir():
        raise FileNotFoundError(f"Image folder not found: {image_folder}")

    template_path = template_path.resolve()
    responses_path = responses_path.resolve()
    image_folder = image_folder.resolve()
    course_id = extract_course_id(responses_path)
    output_path = (
        output_path or build_output_path(template_path, course_id=course_id)
    ).resolve()
    if output_path == template_path:
        raise ValueError("Output path must not overwrite the template workbook.")

    template_workbook = load_workbook(template_path)
    if len(template_workbook.worksheets) != 4:
        raise ValueError(
            "The formatted template must contain exactly four worksheets."
        )
    template_course_id = find_template_course_id(template_workbook)
    used_sheet_titles: set[str] = set()
    for sheet in template_workbook.worksheets:
        sheet.title = safe_sheet_title(
            replace_course_id(sheet.title, template_course_id, course_id),
            used_sheet_titles,
        )
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    cell.value = replace_course_id(
                        cell.value, template_course_id, course_id
                    )

    template_sheet = template_workbook.worksheets[0]
    template_header_row = find_header_row(template_sheet)
    source_headers = [
        template_sheet.cell(template_header_row, column).value
        for column in range(1, template_sheet.max_column + 1)
    ]
    source_headers = [
        header
        for header in source_headers
        if header is not None
        and not is_header(header, "STT")
        and not is_header(header, IMAGE_HEADER)
    ]
    source_workbook = load_workbook(responses_path, data_only=True)
    if not source_workbook.worksheets:
        raise ValueError("The response workbook has no worksheets.")
    source_sheet = source_workbook.worksheets[0]
    source_columns = find_source_columns(source_sheet, source_headers)
    students = collect_response_rows(source_sheet, source_columns)
    image_map = find_images(image_folder)
    used_image_numbers: set[int] = set()
    expected_image_sources: dict[str, dict[str, Path]] = {}

    for sheet in template_workbook.worksheets:
        header_row = find_header_row(sheet)
        data_start_row = header_row + 1
        headers = [
            sheet.cell(header_row, column).value
            for column in range(1, sheet.max_column + 1)
        ]
        max_column = max(sheet.max_column, len(headers))
        formula_by_column = {}
        if data_start_row <= sheet.max_row:
            for column, header in enumerate(headers, start=1):
                if is_header(header, "Tên đăng nhập"):
                    formula = sheet.cell(data_start_row, column).value
                    if isinstance(formula, str) and formula.startswith("="):
                        formula_by_column[column] = formula

        for row_number in range(data_start_row, sheet.max_row + 1):
            for column in range(1, max_column + 1):
                sheet.cell(row_number, column).value = None
        if sheet._images:
            sheet._images.clear()

        image_column = next(
            (
                column
                for column, header in enumerate(headers, start=1)
                if is_header(header, IMAGE_HEADER)
            ),
            None,
        )
        original_table_ends = []
        for table in sheet.tables.values():
            _, _, _, table_end = range_boundaries(table.ref)
            original_table_ends.append(table_end)
        original_data_end = max(original_table_ends, default=data_start_row - 1)
        prototype_row = data_start_row
        sheet_image_sources: dict[str, Path] = {}

        for student_number, values in enumerate(students, start=1):
            row_number = data_start_row + student_number - 1
            if row_number > original_data_end:
                copy_row_style(sheet, prototype_row, row_number, max_column)

            for column, header in enumerate(headers, start=1):
                if header is None:
                    continue
                cell = sheet.cell(row_number, column)
                if is_header(header, "STT"):
                    cell.value = student_number
                elif is_header(header, IMAGE_HEADER):
                    cell.value = None
                elif is_header(header, "Tên đăng nhập"):
                    cell.value = formula_by_column.get(column)
                elif any(
                    is_header(header, attendance_header)
                    for attendance_header in ("day1", "day2", "day3")
                ):
                    cell.value = None
                else:
                    cell.value = values.get(header)

            if image_column is not None:
                sheet.row_dimensions[row_number].height = max(
                    sheet.row_dimensions[row_number].height or 0,
                    IMAGE_ROW_HEIGHT,
                )
                image_path = image_map.get(student_number)
                if image_path:
                    image_cell = (
                        f"{get_column_letter(image_column)}{row_number}"
                    )
                    sheet_image_sources[image_cell] = image_path
                    used_image_numbers.add(student_number)

        resize_sheet_tables(sheet, header_row, len(students))
        expected_image_sources[sheet.title] = sheet_image_sources
        print(
            f"Prepared sheet '{sheet.title}': {len(students)} student(s)"
            + (
                f", {len(used_image_numbers)} image(s)."
                if image_column is not None
                else "."
            )
        )

    for number in sorted(set(range(1, len(students) + 1)) - used_image_numbers):
        print(f"Warning: no matching image for student number {number}.")
    extra_images = sorted(set(image_map) - set(range(1, len(students) + 1)))
    if extra_images:
        print(f"Warning: unused image number(s): {', '.join(map(str, extra_images))}")

    if hasattr(template_workbook, "calculation"):
        template_workbook.calculation.fullCalcOnLoad = True
        template_workbook.calculation.forceFullCalc = True
        template_workbook.calculation.calcMode = "auto"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_output = output_path.with_name(
        f".{output_path.stem}.{uuid4().hex}.tmp{output_path.suffix}"
    )
    template_workbook.save(temporary_output)

    try:
        check_workbook = load_workbook(temporary_output)
        if len(check_workbook.worksheets) != 4:
            raise RuntimeError("Output validation failed: expected four worksheets.")
        output_course_id = find_template_course_id(check_workbook)
        if output_course_id != course_id:
            raise RuntimeError(
                f"Output validation failed: expected course identifier {course_id}."
            )
        for sheet in check_workbook.worksheets:
            header_row = find_header_row(sheet)
            table_end = max(
                (
                    range_boundaries(table.ref)[3]
                    for table in sheet.tables.values()
                ),
                default=header_row,
            )
            if table_end != header_row + len(students):
                raise RuntimeError(
                    f"Output validation failed: unexpected student row count "
                    f"in '{sheet.title}'."
                )
        check_workbook.close()

        place_images_in_cell(temporary_output, expected_image_sources)
        temporary_output.replace(output_path)
    finally:
        if temporary_output.exists():
            temporary_output.unlink()

    print(f"Created and verified: {output_path}")


def parse_args() -> argparse.Namespace:
    project_folder = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--template",
        type=Path,
        default=None,
        help=(
            "Path to the formatted Excel template. Opens a file picker when "
            "omitted."
        ),
    )
    parser.add_argument(
        "--responses",
        type=Path,
        default=project_folder / RESPONSES_NAME,
        help="Path to the response workbook.",
    )
    parser.add_argument(
        "--images",
        type=Path,
        default=project_folder / IMAGE_FOLDER_NAME,
        help="Folder containing numbered student photos.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help=(
            "Path for the generated workbook. Defaults to the template filename "
            "with the run date in ddmmyyyy format."
        ),
    )
    return parser.parse_args()


def browse_for_template(project_folder: Path) -> Path | None:
    try:
        from tkinter import TclError, filedialog
    except ImportError as error:
        raise RuntimeError(
            "The template picker is unavailable. Pass --template with a "
            "template path."
        ) from error

    try:
        selected = filedialog.askopenfilename(
            title="Select the formatted Excel template",
            initialdir=str(project_folder),
            filetypes=[("Excel workbooks", "*.xlsx")],
        )
    except TclError as error:
        raise RuntimeError(
            "Unable to open the template picker. Pass --template with a "
            "template path."
        ) from error

    return Path(selected) if selected else None


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(errors="backslashreplace")
    args = parse_args()
    try:
        template_path = args.template
        if template_path is None:
            template_path = browse_for_template(Path(__file__).resolve().parent)
            if template_path is None:
                raise RuntimeError("Template selection was cancelled.")
        create_workbook(
            template_path, args.responses, args.images, args.output
        )
    except (FileNotFoundError, ImportError, ValueError, OSError, RuntimeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
