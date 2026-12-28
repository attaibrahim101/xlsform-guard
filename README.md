# xlsform-guard

A conservative pre-deployment review tool for XLSForm revisions. It compares a published form with a proposed version and flags changes that may affect data already collected.

The Python package currently lives in [xlsform-guard/](xlsform-guard/).

## What it checks

- Removed, renamed or moved questions and changed question types.
- Removed and added internal choices.
- Changes to selected data-relevant metadata, including \`choice_filter\`, \`appearance\`, \`repeat_count\` and Entity \`save_to\` mappings.
- External CSV choices used by \`select_one_from_file\` and \`select_multiple_from_file\`.

Changes are classified as **breaking**, **review**, or **safe**. Uncertain cases are flagged for human review rather than silently treated as safe.

## Install and use

Python 3.10 or newer is required. The package is not yet published to PyPI.

\`\`\`bash
cd xlsform-guard
pip install .
xlsform-guard published.xlsx proposed.xlsx
\`\`\`

See the [package README](xlsform-guard/README.md) for command options and the [compatibility notes](xlsform-guard/COMPATIBILITY.md) for verified ODK and KoboToolbox behaviour and known limitations.

## Development

\`\`\`bash
cd xlsform-guard
pip install -e '.[dev]'
pytest
ruff check .
\`\`\`

Tests use synthetic workbooks and CSV datasets. Do not commit real forms or submissions.

## Important limitations

- The tool does not validate XLSForm syntax. Use pyxform for conversion and validation.
- External choice comparison currently supports CSV only. XML and GeoJSON sources are reported as unsupported.
- A clean report is not a guarantee that a form is safe to deploy. Test the proposed form in the target platform before deployment.

Licensed under the MIT License. See [LICENSE](LICENSE).
