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
        "choice_filter", "appearance", "repeat_count", "save_to", "parameters",
    ))
    for row in survey:
        values = list(row) + [""] * (4 - len(row))
        values.extend(metadata.get(values[1], {}).get(key, "")
                      for key in ("choice_filter", "appearance", "repeat_count", "save_to", "parameters"))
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


def make_external(
    path,
    csv_name="choices.csv",
    parameters="",
    csv_text=None,
    question_type="select_one_from_file",
    version="1",
):
    from pathlib import Path

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    survey = [
        ("text", "cname", "Child name", ""),
        (f"{question_type} {csv_name}", "region", "Region", ""),
    ]
    metadata = {"region": {"parameters": parameters}}
    make(path, survey=survey, metadata=metadata, version=version)
    if csv_text is not None:
        (path.parent / csv_name).write_text(csv_text, encoding="utf-8")
    return str(path)


def test_external_csv_choices_are_loaded_and_compared(tmp_path, capsys):
    old = make_external(
        tmp_path / "old" / "form.xlsx",
        csv_text="name,label\nnorth,North\nsouth,South\n",
    )
    new = make_external(
        tmp_path / "new" / "form.xlsx",
        csv_text="name,label\nnorth,Northern region\neast,East\n",
    )
    code = main([old, new, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    codes = {change["code"] for change in changes}
    assert code == 1
    assert "external-choice-removed" in codes
    assert "external-choice-relabelled" in codes
    assert "external-choice-added" in codes


def test_external_csv_missing_file_is_review(tmp_path, capsys):
    old = make_external(tmp_path / "old" / "form.xlsx", csv_text="name,label\na,A\n")
    new = make_external(tmp_path / "new" / "form.xlsx", csv_text=None, version="2")
    code = main([old, new, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    assert code == 0
    assert any(change["code"] == "external-choice-unavailable" for change in changes)


def test_external_csv_invalid_duplicate_values_are_review(tmp_path, capsys):
    old = make_external(
        tmp_path / "old" / "form.xlsx",
        csv_text="name,label\na,A\na,Another A\n",
    )
    new = make_external(
        tmp_path / "new" / "form.xlsx",
        csv_text="name,label\na,A\n",
        version="2",
    )
    code = main([old, new, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    assert code == 0
    assert any(change["code"] == "external-choice-unavailable" for change in changes)


def test_external_csv_custom_value_label_columns_and_parameters(tmp_path, capsys):
    old = make_external(
        tmp_path / "old" / "form.xlsx",
        parameters="value=code label=title search=region",
        csv_text="code,title,region\n01,North,1\n02,South,2\n",
    )
    new = make_external(
        tmp_path / "new" / "form.xlsx",
        parameters="value=code label=title search=region",
        csv_text="code,title,region\n01,North,1\n02,South,2\n",
    )
    code = main([old, new, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    assert code == 0
    assert changes == []


def test_external_csv_path_traversal_is_review(tmp_path, capsys):
    old = make_external(tmp_path / "old" / "form.xlsx", csv_name="../outside.csv")
    new = make_external(tmp_path / "new" / "form.xlsx", csv_name="../outside.csv", version="2")
    code = main([old, new, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    assert code == 0
    assert any(change["code"] == "external-choice-unavailable" for change in changes)


def test_external_csv_label_changes_are_review_not_breaking(tmp_path, capsys):
    old = make_external(tmp_path / "old" / "form.xlsx", csv_text="name,label\na,Alpha\n")
    new = make_external(tmp_path / "new" / "form.xlsx", csv_text="name,label\na,Changed Alpha\n", version="2")
    code = main([old, new, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    assert code == 0
    assert any(change["code"] == "external-choice-relabelled" for change in changes)
    assert not any(change["level"] == "breaking" and "external-choice" in change["code"]
                   for change in changes)


def test_external_select_multiple_from_file_is_recognized(tmp_path):
    from xlsform_guard.form import load

    path = make_external(
        tmp_path / "form.xlsx",
        question_type="select_multiple_from_file",
        csv_text="name,label\na,A\n",
    )
    form = load(path)
    assert form.questions["region"].external_file == "choices.csv"
    assert form.questions["region"].external_choices.status == "ok"


def test_external_csv_parameter_value_and_label_columns_must_exist(tmp_path):
    from xlsform_guard.form import load

    path = make_external(
        tmp_path / "form.xlsx",
        parameters="value=code label=title",
        csv_text="code,caption\n01,North\n",
    )
    form = load(path)
    assert form.questions["region"].external_choices.status == "invalid"


def test_external_csv_empty_label_is_invalid(tmp_path):
    from xlsform_guard.form import load

    path = make_external(tmp_path / "form.xlsx", csv_text="name,label\na,\n")
    form = load(path)
    assert form.questions["region"].external_choices.status == "invalid"


def test_external_csv_in_media_directory_is_loaded(tmp_path):
    from xlsform_guard.form import load

    path = make_external(tmp_path / "form.xlsx", csv_text=None)
    media = tmp_path / "media"
    media.mkdir()
    (media / "choices.csv").write_text("name,label\na,A\n", encoding="utf-8")
    form = load(path)
    assert form.questions["region"].external_choices.status == "ok"
    assert list(form.questions["region"].external_choices.rows) == ["a"]


def test_external_csv_duplicate_headers_are_invalid(tmp_path):
    from xlsform_guard.form import load

    path = make_external(
        tmp_path / "form.xlsx",
        csv_text="name,label,label\na,A,Another A\n",
    )
    form = load(path)
    assert form.questions["region"].external_choices.status == "invalid"


def test_external_csv_extra_column_change_is_review(tmp_path, capsys):
    old = make_external(
        tmp_path / "old" / "form.xlsx",
        csv_text="name,label,region\na,Alpha,north\n",
    )
    new = make_external(
        tmp_path / "new" / "form.xlsx",
        csv_text="name,label,region\na,Alpha,south\n",
        version="2",
    )
    code = main([old, new, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    assert code == 0
    assert any(change["code"] == "external-choice-row-changed" for change in changes)
    assert not any(change["level"] == "breaking" for change in changes)


def test_external_csv_rejects_duplicate_file_in_root_and_media(tmp_path):
    from xlsform_guard.form import load

    path = make_external(tmp_path / "form.xlsx", csv_text="name,label\na,A\n")
    media = tmp_path / "media"
    media.mkdir()
    (media / "choices.csv").write_text("name,label\na,A\n", encoding="utf-8")
    form = load(path)
    assert form.questions["region"].external_choices.status == "invalid"


def test_non_csv_external_choice_file_is_explicitly_unsupported(tmp_path):
    from xlsform_guard.form import load

    path = make_external(
        tmp_path / "form.xlsx",
        csv_name="choices.xml",
        csv_text="<root />",
    )
    external = load(path).questions["region"].external_choices
    assert external.status == "unsupported"
    assert "only CSV files are compared" in external.reason


def test_external_csv_short_row_is_invalid(tmp_path):
    from xlsform_guard.form import load

    path = make_external(
        tmp_path / "form.xlsx",
        csv_text="name,label,region\na,Alpha\n",
    )
    external = load(path).questions["region"].external_choices
    assert external.status == "invalid"
    assert "fewer values than the header" in external.reason




@pytest.mark.parametrize(
    ("old_parameters", "new_parameters", "old_csv", "new_csv"),
    [
        (
            "value=code,label=title",
            "value=id,label=description",
            "code,title\n01,North\n02,South\n",
            "id,description\n01,North\n03,East\n",
        ),
        (
            "value=code,label=title",
            "value=code,label=display",
            "code,title\n01,North\n",
            "code,display\n01,North\n",
        ),
    ],
)
def test_external_csv_mapping_change_skips_row_level_comparison(
    tmp_path, capsys, old_parameters, new_parameters, old_csv, new_csv
):
    old = make_external(
        tmp_path / "old" / "form.xlsx",
        parameters=old_parameters,
        csv_text=old_csv,
    )
    new = make_external(
        tmp_path / "new" / "form.xlsx",
        parameters=new_parameters,
        csv_text=new_csv,
        version="2",
    )

    code = main([old, new, "--format", "json"])
    changes = json.loads(capsys.readouterr().out)
    codes = {change["code"] for change in changes}

    assert code == 0
    assert "external-choice-columns-changed" in codes
    # The survey parameters also changed, so the generic metadata warning is valid.
    assert "parameters-changed" in codes
    assert "external-choice-unavailable" not in codes
    assert not any(code.startswith("external-choice-") and code not in {
        "external-choice-columns-changed"
    } for code in codes)
    assert not any(change["level"] == "breaking" for change in changes)


def test_external_select_without_filename_is_invalid(tmp_path):
    from xlsform_guard.form import load

    path = make_external(
        tmp_path / "form.xlsx",
        csv_name="",
        csv_text=None,
    )
    external = load(path).questions["region"].external_choices
    assert external is not None
    assert external.status == "invalid"
    assert "must be a filename" in external.reason

def test_external_csv_symlink_cannot_escape_workbook_directory(tmp_path):
    from xlsform_guard.form import load

    path = make_external(tmp_path / "form" / "form.xlsx", csv_text=None)
    workbook_dir = tmp_path / "form"
    outside = tmp_path / "outside.csv"
    outside.write_text("name,label\\na,A\\n", encoding="utf-8")
    link = workbook_dir / "choices.csv"
    try:
        link.symlink_to(outside)
    except (NotImplementedError, OSError) as error:
        pytest.skip(f"symlinks are unavailable: {error}")

    external = load(path).questions["region"].external_choices
    assert external.status == "invalid"
    assert "outside an allowed form directory" in external.reason


def test_external_csv_media_directory_symlink_cannot_escape(tmp_path):
    from xlsform_guard.form import load

    path = make_external(tmp_path / "form" / "form.xlsx", csv_text=None)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "choices.csv").write_text("name,label\\na,A\\n", encoding="utf-8")
    try:
        (tmp_path / "form" / "media").symlink_to(outside, target_is_directory=True)
    except (NotImplementedError, OSError) as error:
        pytest.skip(f"directory symlinks are unavailable: {error}")

    external = load(path).questions["region"].external_choices
    assert external.status == "invalid"
    assert "media directory resolves outside" in external.reason



@pytest.mark.parametrize(
    ("csv_text", "reason"),
    [
        ("name,label\na,A,extra\n", "more values than the header"),
        ('name,label\na,"unterminated\n', "unexpected end of data"),
    ],
)
def test_external_csv_malformed_rows_are_invalid(tmp_path, csv_text, reason):
    from xlsform_guard.form import load

    path = make_external(tmp_path / "form.xlsx", csv_text=csv_text)
    external = load(path).questions["region"].external_choices
    assert external.status == "invalid"
    assert reason in external.reason


def test_external_csv_row_limit_is_enforced(tmp_path, monkeypatch):
    from xlsform_guard import form as form_module

    monkeypatch.setattr(form_module, "MAX_EXTERNAL_ROWS", 1)
    path = make_external(
        tmp_path / "form.xlsx",
        csv_text="name,label\na,A\nb,B\n",
    )
    external = form_module.load(path).questions["region"].external_choices
    assert external.status == "invalid"
    assert "more than 1 data rows" in external.reason


def test_external_csv_byte_limit_is_enforced(tmp_path, monkeypatch):
    from xlsform_guard import form as form_module

    monkeypatch.setattr(form_module, "MAX_EXTERNAL_BYTES", 1024 * 1024)
    csv_text = "name,label\nx," + "A" * (1024 * 1024 + 1) + "\n"
    path = make_external(tmp_path / "form.xlsx", csv_text=csv_text)
    external = form_module.load(path).questions["region"].external_choices
    assert external.status == "invalid"
    assert "larger than 1 MB" in external.reason


@pytest.mark.parametrize(
    "csv_text",
    [
        "name,label\n,No value\n",
        "name,label\nno-label,\n",
    ],
)
def test_external_csv_empty_required_choice_fields_are_invalid(tmp_path, csv_text):
    from xlsform_guard.form import load

    path = make_external(tmp_path / "form.xlsx", csv_text=csv_text)
    external = load(path).questions["region"].external_choices
    assert external.status == "invalid"
    assert "empty" in external.reason


def test_external_csv_unicode_equivalent_choice_values_are_duplicates(tmp_path):
    from xlsform_guard.form import load

    path = make_external(
        tmp_path / "form.xlsx",
        csv_text="name,label\ncafé,Cafe\ncafe\u0301,Another cafe\n",
    )
    external = load(path).questions["region"].external_choices
    assert external.status == "invalid"
    assert "duplicate choice value" in external.reason


def test_external_csv_multiple_select_rejects_whitespace_in_choice_values(tmp_path):
    from xlsform_guard.form import load

    path = make_external(
        tmp_path / "form.xlsx",
        question_type="select_multiple_from_file",
        csv_text="name,label\nnot valid,Not valid\n",
    )
    external = load(path).questions["region"].external_choices
    assert external.status == "invalid"
    assert "contains whitespace" in external.reason


def test_xlsx_unpacked_size_limit_is_enforced(tmp_path, monkeypatch):
    from xlsform_guard import form as form_module

    monkeypatch.setattr(form_module, "MAX_UNPACKED", 1)
    path = make(tmp_path / "oversized.xlsx")
    with pytest.raises(FormError, match="unpacked content is too large"):
        form_module.load(path)


def test_external_csv_utf8_bom_and_whitespace_headers_are_supported(tmp_path):
    from xlsform_guard.form import load

    path = make_external(
        tmp_path / "form.xlsx",
        csv_text="\ufeff name , label \nnorth,North\n",
    )
    external = load(path).questions["region"].external_choices
    assert external.status == "ok"
    assert external.rows["north"]["label"] == "North"


def test_external_csv_quoted_commas_and_embedded_newlines_are_preserved(tmp_path):
    from xlsform_guard.form import load

    path = make_external(
        tmp_path / "form.xlsx",
        csv_text='name,label\nnorth,"Northern, region"\nsouth,"Southern\nregion"\n',
    )
    external = load(path).questions["region"].external_choices
    assert external.status == "ok"
    assert external.rows["north"]["label"] == "Northern, region"
    assert external.rows["south"]["label"] == "Southern\nregion"


def test_external_csv_invalid_utf8_is_reported(tmp_path):
    from xlsform_guard.form import load

    path = make_external(tmp_path / "form.xlsx", csv_text="name,label\nx,X\n")
    (tmp_path / "choices.csv").write_bytes(b"name,label\nx,\xff\n")
    external = load(path).questions["region"].external_choices
    assert external.status == "invalid"
