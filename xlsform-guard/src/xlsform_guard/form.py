"""Read the parts of an XLSForm that affect collected data."""
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

MAX_BYTES = 10 * 1024 * 1024
MAX_UNPACKED = 100 * 1024 * 1024
MAX_ROWS = 50_000
ALIASES = {"int": "integer", "string": "text", "add select one prompt using": "select_one"}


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
    """Return (type, list_name), folding XLSForm spelling variants."""
    text = re.sub(r"\s+", " ", raw.strip())
    text = re.sub(r"^(begin|end) (group|repeat)$", r"\1_\2", text, flags=re.I)
    text = re.sub(r"^select (one|multiple)( from)? ", r"select_\1 ", text, flags=re.I)
    head, _, rest = text.partition(" ")
    head = ALIASES.get(head.lower(), head.lower())
    if head.startswith(("select_", "rank")):
        return head, rest.removesuffix(" or_other").strip()
    return (f"{head} {rest}" if rest else head), ""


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
        return _build(book, path.name)
    finally:
        book.close()


def _build(book, filename):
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
        questions[key] = Question(
            path=key, name=name, type=kind, list_name=list_name,
            labels={k: v for k, v in row.items() if k.startswith("label") and v},
            logic={k: row.get(k, "") for k in ("relevant", "constraint", "calculation", "required")},
            metadata={k: row.get(k, "") for k in ("choice_filter", "appearance", "repeat_count", "save_to")},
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
