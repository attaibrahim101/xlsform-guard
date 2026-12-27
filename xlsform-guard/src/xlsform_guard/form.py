"""Read the parts of an XLSForm that affect collected data."""
import csv
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

MAX_BYTES = 10 * 1024 * 1024
MAX_UNPACKED = 100 * 1024 * 1024
MAX_ROWS = 50_000
MAX_EXTERNAL_BYTES = 10 * 1024 * 1024
MAX_EXTERNAL_ROWS = 50_000
ALIASES = {"int": "integer", "string": "text", "add select one prompt using": "select_one"}
EXTERNAL_SELECT_TYPES = {"select_one_from_file", "select_multiple_from_file"}


class FormError(ValueError):
    """The file cannot be read as an XLSForm."""


@dataclass
class Question:
    path: str
    name: str
    type: str
    list_name: str = ""
    labels: dict = field(default_factory=dict)
    logic: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    external_file: str = ""
    external_choices: "ExternalChoices | None" = None


@dataclass
class ExternalChoices:
    filename: str
    status: str
    reason: str = ""
    value_column: str = "name"
    label_column: str = "label"
    rows: dict = field(default_factory=dict)
    order: tuple = ()


@dataclass
class Form:
    questions: dict
    choices: dict
    form_id: str
    version: str


def _text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _rows(book, sheet):
    if sheet not in book.sheetnames:
        return []
    values = book[sheet].iter_rows(values_only=True)
    header = [_text(h).lower() for h in next(values, ())]
    rows = []
    for number, row in enumerate(values, start=2):
        if number > MAX_ROWS:
            raise FormError(f"{sheet}: more than {MAX_ROWS} rows")
        record = {h: _text(v) for h, v in zip(header, row, strict=False) if h}
        if any(record.values()):
            record["_row"] = number
            rows.append(record)
    return rows


def _parse_type(raw):
    """Return (type, list name or external filename), folding XLSForm spelling variants."""
    text = re.sub(r"\s+", " ", raw.strip())
    text = re.sub(r"^(begin|end) (group|repeat)$", r"\1_\2", text, flags=re.I)
    text = re.sub(r"^select (one|multiple)( from)? ", r"select_\1 ", text, flags=re.I)
    head, _, rest = text.partition(" ")
    head = ALIASES.get(head.lower(), head.lower())
    if head.startswith(("select_", "rank")):
        return head, rest.removesuffix(" or_other").strip()
    return (f"{head} {rest}" if rest else head), ""


def _external_columns(parameters):
    columns = {"value": "name", "label": "label"}
    if not parameters:
        return columns, ""
    tokens = re.split(r"[,\s]+", parameters.strip())
    for item in tokens:
        if not item:
            continue
        key, separator, value = item.partition("=")
        if not separator or not key or not value:
            return columns, f"malformed external-choice parameter '{item}'"
        if key.lower() in columns:
            columns[key.lower()] = value
    if columns["value"] == columns["label"]:
        return columns, "value and label parameters refer to the same CSV column"
    return columns, ""


def _load_external_choices(workbook_path, filename, parameters, question_type):
    columns, parameter_error = _external_columns(parameters)
    dataset = ExternalChoices(
        filename=filename,
        status="invalid" if parameter_error else "missing",
        reason=parameter_error,
        value_column=columns["value"],
        label_column=columns["label"],
    )
    if parameter_error:
        return dataset
    # Validate the reference before inspecting its format. An empty or unsafe
    # filename is invalid, not an unsupported external dataset.
    if not filename or Path(filename).name != filename or "/" in filename or "\\" in filename:
        dataset.status = "invalid"
        dataset.reason = "external CSV reference must be a filename in the workbook directory"
        return dataset

    if Path(filename).suffix.lower() != ".csv":
        dataset.status = "unsupported"
        dataset.reason = (
            f"external choice format '{Path(filename).suffix or 'unknown'}' is unsupported; "
            "only CSV files are compared"
        )
        return dataset

    # XLSForm external media references are filenames. Do not follow paths
    # outside the directory containing the workbook.
    workbook_dir = Path(workbook_path).resolve().parent
    media_dir = workbook_dir / "media"
    media_root = media_dir.resolve()
    if media_root.parent != workbook_dir:
        dataset.status = "invalid"
        dataset.reason = "media directory resolves outside the workbook directory"
        return dataset
    candidates = [
        (workbook_dir / filename).resolve(),
        (media_root / filename).resolve(),
    ]
    if any(candidate.parent not in (workbook_dir, media_root) for candidate in candidates):
        dataset.status = "invalid"
        dataset.reason = "external CSV reference resolves outside an allowed form directory"
        return dataset
    existing = [candidate for candidate in candidates if candidate.is_file()]
    if len(existing) > 1:
        dataset.status = "invalid"
        dataset.reason = "external CSV file exists in both the workbook and media directories"
        return dataset
    if not existing:
        dataset.status = "missing"
        dataset.reason = "referenced CSV file was not found beside the XLSForm or in its media directory"
        return dataset
    csv_path = existing[0]
    try:
        if csv_path.stat().st_size > MAX_EXTERNAL_BYTES:
            dataset.status = "invalid"
            dataset.reason = f"CSV file is larger than {MAX_EXTERNAL_BYTES // (1024 * 1024)} MB"
            return dataset
        with csv_path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            headers = reader.fieldnames or []
            if not headers or any(not header or not header.strip() for header in headers):
                raise ValueError("CSV file has an empty or missing header")
            normalized = [unicodedata.normalize("NFC", header.strip()) for header in headers]
            if len(normalized) != len(set(normalized)):
                raise ValueError("CSV file contains duplicate column names")
            columns["value"] = unicodedata.normalize("NFC", columns["value"].strip())
            columns["label"] = unicodedata.normalize("NFC", columns["label"].strip())
            if columns["value"] not in normalized or columns["label"] not in normalized:
                raise ValueError(
                    f"CSV file must contain '{columns['value']}' and '{columns['label']}' columns"
                )
            records = {}
            order = []
            for number, row in enumerate(reader, start=2):
                if number - 1 > MAX_EXTERNAL_ROWS:
                    raise ValueError(f"CSV file has more than {MAX_EXTERNAL_ROWS} data rows")
                if None in row:
                    raise ValueError(f"CSV row {number} has more values than the header")
                if any(value is None for value in row.values()):
                    raise ValueError(f"CSV row {number} has fewer values than the header")
                record = {
                    unicodedata.normalize("NFC", key.strip()): (
                        unicodedata.normalize("NFC", value) if value is not None else ""
                    )
                    for key, value in row.items() if key is not None
                }
                if not any(value for value in record.values()):
                    continue
                value = record.get(columns["value"], "")
                label = record.get(columns["label"], "")
                if not value or not value.strip():
                    raise ValueError(f"CSV row {number} has an empty '{columns['value']}' value")
                if not label or not label.strip():
                    raise ValueError(f"CSV row {number} has an empty '{columns['label']}' label")
                if value in records:
                    raise ValueError(f"CSV contains duplicate choice value '{value}'")
                if (
                    question_type == "select_multiple_from_file"
                    and any(character.isspace() for character in value)
                ):
                    raise ValueError(
                        f"CSV choice value '{value}' contains whitespace, which is not supported "
                        "for select_multiple_from_file"
                    )
                records[value] = record
                order.append(value)
        dataset.status = "ok"
        dataset.reason = ""
        dataset.rows = records
        dataset.order = tuple(order)
    except (OSError, UnicodeError, csv.Error, ValueError) as error:
        dataset.status = "invalid"
        dataset.reason = str(error)
    return dataset


def load(path):
    path = Path(path)
    if path.suffix.lower() != ".xlsx":
        raise FormError(f"{path.name}: only .xlsx files are supported")
    try:
        if path.stat().st_size > MAX_BYTES:
            raise FormError(f"{path.name}: file is larger than 10 MB")
        with zipfile.ZipFile(path) as archive:
            if sum(i.file_size for i in archive.infolist()) > MAX_UNPACKED:
                raise FormError(f"{path.name}: unpacked content is too large")
        book = load_workbook(path, read_only=True, data_only=True)
    except FormError:
        raise
    except Exception as error:
        raise FormError(f"{path.name}: cannot open workbook ({error})") from error
    try:
        return _build(book, path)
    finally:
        book.close()


def _build(book, workbook_path):
    filename = Path(workbook_path).name
    if "survey" not in book.sheetnames:
        raise FormError(f"{filename}: no 'survey' sheet")
    questions, stack = {}, []
    for row in _rows(book, "survey"):
        kind, list_name = _parse_type(row.get("type", ""))
        where = f"{filename}: survey row {row['_row']}"
        if kind in ("end_group", "end_repeat"):
            if not stack or stack[-1][1] != kind.replace("end", "begin"):
                raise FormError(f"{where}: unmatched {kind}")
            stack.pop()
            continue
        if not kind:
            continue
        name = row.get("name", "")
        if not name:
            raise FormError(f"{where}: question has no name")
        key = "/".join([part for part, _ in stack] + [name])
        if key in questions:
            raise FormError(f"{where}: duplicate name '{key}'")
        external_file = list_name if kind in EXTERNAL_SELECT_TYPES else ""
        questions[key] = Question(
            path=key, name=name, type=kind,
            list_name="" if external_file else list_name,
            labels={k: v for k, v in row.items() if k.startswith("label") and v},
            logic={k: row.get(k, "") for k in ("relevant", "constraint", "calculation", "required")},
            metadata={k: row.get(k, "") for k in (
                "choice_filter", "appearance", "repeat_count", "save_to", "parameters"
            )},
            external_file=external_file,
            external_choices=(
                _load_external_choices(workbook_path, external_file, row.get("parameters", ""), kind)
                if kind in EXTERNAL_SELECT_TYPES else None
            ),
        )
        if kind in ("begin_group", "begin_repeat"):
            stack.append((name, kind))
    if stack:
        raise FormError(f"{filename}: '{stack[-1][0]}' is never closed")

    choices = {}
    for row in _rows(book, "choices"):
        list_name = row.get("list_name") or row.get("list name", "")
        value = row.get("name") or row.get("value", "")
        if list_name and value:
            labels = {k: v for k, v in row.items() if k.startswith("label") and v}
            choices.setdefault(list_name, {}).setdefault(value, labels)

    settings = (_rows(book, "settings") or [{}])[0]
    return Form(questions, choices, settings.get("form_id", ""), settings.get("version", ""))
