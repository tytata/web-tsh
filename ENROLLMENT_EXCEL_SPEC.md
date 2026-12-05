# Enrollment workbook generation specification

## Purpose

Define how `create_enrollment_excel.py` generates a dated, four-sheet student
workbook from the course response workbook and numbered student photos.

## Inputs and output

- The formatting/template workbook is selected with `--template`. When the
  command-line script is run interactively without `--template`, open a native
  file picker for the user to select an `.xlsx` template instead of looking up
  a fixed template filename automatically. If the user cancels, stop without
  generating an output and report that no template was selected. Supplying
  `--template` explicitly bypasses the picker.
- The response workbook is the `LỚP TRUNG CẤP ... KHOÁ <class-id> (Responses).xlsx`
  file in the project folder by default. Its course identifier is read from
  the filename; for the supplied workbook this identifier is `2.18`.
- Numbered student photos are read from the `anh` folder. A photo filename
  begins with the student's STT, followed by a separator and a filename
  extension supported by the script.
- By default, the output is written beside the inputs. Its filename follows
  the template name. Replace a course placeholder of the form `N.xx` (where
  `N` is a numeric course level, such as `1.xx` or `2.xx`) in the template
  filename with the course identifier parsed from the response filename, and
  replace `ddmmyyy` with the run date in `ddmmyyyy` format. Preserve the rest
  of the template filename. The template file is not overwritten.

## Workbook behavior

- Preserve the template's four worksheets and their order. Replace the course
  identifier in applicable worksheet names and template-originated text/cell
  values with the identifier parsed from the response filename. This includes
  course identifiers such as `2.18` already written in the template's sheet
  contents, not only identifiers in worksheet names. The response-derived
  identifier is the source of truth: replace both a generic `N.xx` course
  placeholder (where `N` is numeric) and the existing numeric template course
  identifier. Preserve values populated from the response workbook and
  unrelated numbers unchanged.
- Populate all four worksheets from the non-empty response records, keeping
  their existing column layout and sheet-specific fields.
- Assign STT values sequentially in response-row order, excluding wholly empty
  response rows. Use the same STT to locate a photo; do not infer a photo from
  the student's name.
- Map source fields by their response header labels, including the long
  birthdate and preliminary-course-date headers. If the response workbook does
  not contain a `GH` column, leave destination `GH` cells blank; missing any
  other required source field is an error. Retain the source's `GH` and `ZALO`
  values where those fields exist in both the response and destination sheets.
- Leave destination fields blank when the response workbook does not supply
  their values. In particular, leave attendance marks blank because the source
  does not contain attendance data.
- Retain the login-name formula in the two student-list worksheets and ensure
  it refers to that sheet's table after the student rows are replaced.
- Place a photo as a native Excel **Place in Cell** image in the template's
  `Ảnh` cell only when a filename's leading number matches a student's STT.
  An image merely anchored over a cell as a floating drawing does not satisfy
  this requirement. Missing photos leave the corresponding photo cell empty.
  Photos are not added to sheets without an `Ảnh` column.
- Keep each in-cell photo within its corresponding image cell and retain the
  template's row and column dimensions. Do not silently fall back to floating
  images if native in-cell placement is unavailable.
- Preserve the source photo's full pixel resolution in the embedded image
  asset. Scaling the photo to fit its cell must affect display sizing only; it
  must not resample the embedded image down to the cell's display dimensions.
- Preserve the four-sheet template's styling and layout, including row and
  column dimensions, hidden columns, fills, fonts, borders, alignment, merged
  cells, freeze panes, print settings, and applicable tables/filters. New
  student rows use the corresponding template row formatting.
- Do not carry stale student rows from the template beyond the response
  records. Preserve sheet-specific headers and non-student layout content.

## Errors and diagnostics

- Fail with a clear error if an input workbook or the `anh` folder is missing,
  the source filename does not contain a course identifier, required source
  fields other than `GH` cannot be mapped, or a photo number is ambiguous.
- If the user cancels template selection, report that no template was selected
  and do not create an output workbook.
- Report photos with no matching student STT and students with no matching
  photo. A missing photo is not an error and does not prevent workbook
  generation.
- Fail with a clear error if native Excel in-cell image placement cannot be
  performed or verified. Do not report a successful output containing floating
  images in place of in-cell images.
- Save to a dated output path distinct from the template path.

## Acceptance criteria

1. The generated workbook opens and has exactly the same four worksheet names
   (with course identifiers updated from the source filename) and order as the
   template.
2. Each worksheet contains the current non-empty response records in input
   order with matching STT and mapped values; unsupported destination fields
   are blank, and attendance marks are blank.
3. Each matching photo is a native Excel **Place in Cell** image in the
   matching STT row's `Ảnh` cell, not a floating image anchored over the cell.
   Unmatched photos and missing photos are reported without assigning an
   incorrect image; a missing photo leaves its cell empty.
4. Each embedded photo retains the source image's pixel width and height; cell
   display sizing does not reduce its stored resolution.
5. Template formatting and hidden-column settings remain intact, and no
   template student rows remain beyond the input record count.
6. The default output filename replaces an `N.xx` placeholder (for example,
   `1.xx` or `2.xx`) with the course identifier from the response filename,
   includes the run date as `ddmmyyyy`, and does not overwrite the template.
7. Validation reopens the saved workbook and verifies sheet count, course
   identifier, student row counts, table/formula references, that each photo
   is a native in-cell image at the matching STT, and that each embedded photo
   retains its source pixel dimensions. Validation must reject floating images
   and downsampled assets as substitutes.
8. Running the command-line script without `--template` lets the user browse
   for an `.xlsx` template; canceling selection creates no output. An explicit
   `--template` path does not open the picker.
9. Given a template containing `1.xx` and a response filename containing
   course identifier `1.53`, generation replaces the placeholder with `1.53`
   in the output filename, worksheet names, and template-originated text.
   When the response workbook has no `GH` column, destination `GH` cells are
   blank and generation continues; absence of another required source field
   still produces a clear error.

## Scope exclusions

- No changes to the source response workbook or the formatting/template
  workbook.
- No attendance calculations or attendance marks are generated.
- No manual editing of response values or photo contents.
