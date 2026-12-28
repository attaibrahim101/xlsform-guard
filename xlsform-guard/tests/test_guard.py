import json

import pytest
from openpyxl import Workbook

from xlsform_guard.cli import main
from xlsform_guard.form import FormError, load

SURVEY = [("text", "cname", "Child name", ""), ("integer", "age", "Age", "yes"),
          ("select one yn", "seen", "Seen?", "")]
CHOICES = [("yn", "yes", "Yes"), ("yn", "no", "No")]


def make(path, survey=SURVEY, choices=CHOICES, version="1", form_id="demo", metadata=None):
    metadata = metadata or {}
    book = Workbook()
    sheet = book.active
    sheet.title = "survey"
    sheet.append((
        "type", "name", "label", "required",
        "choice_filter", "appearance", "repeat_count", "save_to",
    ))
    for row in survey:
        values = list(row) + [""] * (4 - len(row))
        values.extend(metadata.get(values[1], {}).get(key, "")
                      for key in ("choice_filter", "appearance", "repeat_count", "save_to"))
        sheet.append(values)
    sheet = book.create_sheet("choices")
    sheet.append(("list_name", "name", "label"))
    for row in choices:
        sheet.append(row)
    sheet = book.create_sheet("settings")
    sheet.append(("form_id", "version"))
    sheet.append((form_id, version))
    book.save(path)
    return str(path)


def run(tmp_path, capsys, *flags, **new):
    args = [make(tmp_path / "a.xlsx"), make(tmp_path / "b.xlsx", **new)]
    code = main([*args, "--format", "json", *flags])
    return code, {(c["level"], c["code"]) for c in json.loads(capsys.readouterr().out)}


def test_identical(tmp_path, capsys):
    assert run(tmp_path, capsys) == (0, set())


@pytest.mark.parametrize(("survey", "expected"), [
    (SURVEY[1:], "field-removed"),
    ([("text", "child_name", "Child name", ""), *SURVEY[1:]], "field-renamed"),
    ([("begin group", "g", "G", ""), SURVEY[0], ("end group", "", "", ""), *SURVEY[1:]], "field-moved"),
    ([SURVEY[0], ("date", "age", "Age", "yes"), SURVEY[2]], "type-changed"),
])
def test_breaking_survey_changes(tmp_path, capsys, survey, expected):
    code, found = run(tmp_path, capsys, survey=survey, version="2")
    assert code == 1 and ("breaking", expected) in found


def test_choices(tmp_path, capsys):
    code, found = run(tmp_path, capsys, choices=[("yn", "yes", "Yes"), ("yn", "dk", "?")], version="2")
    assert code == 1
    assert found == {("breaking", "choice-removed"), ("safe", "choice-added")}


def test_choice_list_change_is_reviewed_even_when_values_match(tmp_path, capsys):
    survey = [*SURVEY[:2], ("select one yn_alt", "seen", "Seen?", "")]
    choices = [*CHOICES, ("yn_alt", "yes", "Yes"), ("yn_alt", "no", "No")]
    args = [
        make(tmp_path / "a.xlsx", choices=choices),
        make(tmp_path / "b.xlsx", survey=survey, choices=choices, version="2"),
    ]
    code = main([*args, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    assert code == 0
    assert any(change["level"] == "review" and change["code"] == "choice-list-changed"
               for change in changes)


def test_safe_addition_and_thresholds(tmp_path, capsys):
    survey = [*SURVEY, ("text", "note", "Note", "")]
    assert run(tmp_path, capsys, survey=survey, version="2")[0] == 0
    required = [*SURVEY, ("text", "note", "Note", "yes")]
    assert run(tmp_path, capsys, "--fail-on", "review", survey=required, version="2")[0] == 1
    assert run(tmp_path, capsys, "--fail-on", "never", survey=SURVEY[1:])[0] == 0


def test_version_and_form_id(tmp_path, capsys):
    _, found = run(tmp_path, capsys, form_id="other")
    assert {("breaking", "form-id-changed"), ("breaking", "version-unchanged")} <= found


@pytest.mark.parametrize("survey", [
    [("begin group", "g", "G", "")],
    [("end repeat", "", "", "")],
    [("text", "a", "A", ""), ("text", "a", "A", "")],
    [("text", "", "A", "")],
])
def test_invalid_forms(tmp_path, survey):
    with pytest.raises(FormError):
        load(make(tmp_path / "bad.xlsx", survey=survey))


def test_unreadable_file_exits_2(tmp_path):
    bad = tmp_path / "bad.xlsx"
    bad.write_text("not a workbook")
    assert main([str(bad), str(bad)]) == 2
    assert main(["missing.xlsx", "missing.xlsx"]) == 2


def test_markdown_escapes(tmp_path, capsys):
    a = make(tmp_path / "a.xlsx")
    b = make(tmp_path / "b.xlsx", choices=[*CHOICES, ("yn", "<b>|x", "x")], version="2")
    main([a, b, "--format", "markdown"])
    out = capsys.readouterr().out
    assert "&lt;b&gt;\\|x" in out


def test_blank_version_unchanged_is_flagged(tmp_path, capsys):
    a = make(tmp_path / "a.xlsx", version="")
    b = make(tmp_path / "b.xlsx", survey=SURVEY[1:], version="")
    main([a, b])
    assert "form changed but version" in capsys.readouterr().out


@pytest.mark.parametrize(("column", "old_value", "new_value", "code"), [
    ("choice_filter", "region = 'north'", "region = 'south'", "choice-filter-changed"),
    ("appearance", "minimal", "horizontal", "appearance-changed"),
    ("repeat_count", "3", "5", "repeat-count-changed"),
])
def test_data_relevant_metadata_changes_are_reviewed(
    tmp_path, capsys, column, old_value, new_value, code
):
    before = {column: old_value}
    after = {column: new_value}
    args = [
        make(tmp_path / "a.xlsx", metadata={"seen": before}),
        make(tmp_path / "b.xlsx", metadata={"seen": after}, version="2"),
    ]
    result = main([*args, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    assert result == 0
    assert any(change["level"] == "review" and change["code"] == code
               for change in changes)


def test_unchanged_metadata_does_not_create_change(tmp_path, capsys):
    metadata = {"seen": {"choice_filter": "region = 'north'", "appearance": "minimal",
                         "repeat_count": "3"}}
    args = [
        make(tmp_path / "a.xlsx", metadata=metadata),
        make(tmp_path / "b.xlsx", metadata=metadata),
    ]
    code = main([*args, "--format", "json"])
    found = {(c["level"], c["code"]) for c in json.loads(capsys.readouterr().out)}
    assert code == 0
    assert found == set()


def test_entity_save_to_mapping_change_is_reviewed(tmp_path, capsys):
    old = {"seen": {"save_to": "child_seen"}}
    new = {"seen": {"save_to": "vaccination_seen"}}
    args = [
        make(tmp_path / "a.xlsx", metadata=old),
        make(tmp_path / "b.xlsx", metadata=new, version="2"),
    ]
    code = main([*args, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    assert code == 0
    assert any(change["level"] == "review" and change["code"] == "save-to-changed"
               for change in changes)


def test_switching_choice_list_does_not_compare_unrelated_values(tmp_path, capsys):
    survey = [*SURVEY[:2], ("select one yn_alt", "seen", "Seen?", "")]
    choices = [
        ("yn", "yes", "Yes"),
        ("yn", "no", "No"),
        ("yn_alt", "agree", "Agree"),
        ("yn_alt", "disagree", "Disagree"),
    ]
    args = [
        make(tmp_path / "a.xlsx", choices=choices),
        make(tmp_path / "b.xlsx", survey=survey, choices=choices, version="2"),
    ]
    code = main([*args, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    codes = {change["code"] for change in changes}
    assert code == 0
    assert "choice-list-changed" in codes
    assert "choice-removed" not in codes
    assert "choice-added" not in codes


def test_same_choice_list_still_detects_choice_changes(tmp_path, capsys):
    choices = [("yn", "yes", "Yes"), ("yn", "agree", "Agree")]
    args = [
        make(tmp_path / "a.xlsx"),
        make(tmp_path / "b.xlsx", choices=choices, version="2"),
    ]
    code = main([*args, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    assert code == 1
    assert any(change["code"] == "choice-removed" for change in changes)
    assert any(change["code"] == "choice-added" for change in changes)
