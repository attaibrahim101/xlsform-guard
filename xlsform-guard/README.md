# xlsform-guard

Compare the published version of an XLSForm with your proposed one, before you upload it, and see which changes affect data already collected.

ODK treats a renamed field, or one moved into another group, as a deletion plus a new field. ODK Central also rejects most type changes. A normal spreadsheet diff shows edited cells but not these consequences.

## Install

Python 3.10+. Not yet on PyPI, so install from a clone:

    pip install .

## Use

    xlsform-guard published.xlsx proposed.xlsx

Example output:

    BREAKING age: type changed from 'integer' to 'date'
    1 breaking, 0 review, 0 safe

| Option | Values | Default |
|---|---|---|
| `--format` | `text`, `json`, `markdown` | `text` |
| `--fail-on` | `breaking`, `review`, `never` | `breaking` |

Exit codes: `0` pass, `1` changes at or above `--fail-on`, `2` a file could not be read.

## What it flags

| Level | Changes |
|---|---|
| breaking | field removed, renamed or moved; type changed; choice removed; `form_id` changed; form changed with the same version |
| review | type changed to `text`; new required field; `relevant`, `constraint`, `calculation` or `required` edited; choice relabelled; `choice_filter`, `appearance`, `repeat_count` or Entity `save_to` mapping changed |
| safe | field or choice added; question label changed |

## Limits

- `.xlsx` only, not `.xls`.
- External choice CSV files are compared for `select_one_from_file` and `select_multiple_from_file`. Only CSV is supported. GeoJSON and XML external datasets are explicitly reported as unsupported and are not compared.
- CSV files are resolved beside the XLSForm or in its `media/` directory. If the same filename exists in both locations, the reference is treated as ambiguous and flagged for review.
- CSV defaults are `name` for choice values and `label` for labels. The survey `parameters` column can override these with `value=column,label=column`.
- Removed external choice values are breaking. Added values, relabelled choices, row-property changes, ordering changes, missing files, and unsupported or invalid datasets are flagged for review.
- Changes to `choice_filter`, `appearance`, `repeat_count`, and Entity `save_to` mappings are flagged for review, not automatically classified as safe or breaking.
- External CSV references are restricted to filenames in the workbook directory or its `media/` directory. Resolved paths are checked to prevent directory and symlink escapes.
- Rename detection is a guess based on matching label and type.
- It does not validate XLSForm syntax. Use pyxform for that.
- See [COMPATIBILITY.md](COMPATIBILITY.md) for the documented ODK and KoboToolbox checks, known limitations, and unsupported formats.

A clean report does not prove a change is safe. Test the new version in a draft.

## Architecture

`form.py` reads the workbook, `diff.py` applies the rules, `cli.py` renders results. `compare(load(a), load(b))` returns a list of `Change(level, code, path, message)`.

## Development

    pip install -e '.[dev]'
    pytest && ruff check .

Tests generate synthetic forms. Never commit real forms or submissions. See CONTRIBUTING.md and ROADMAP.md.

MIT licence.
