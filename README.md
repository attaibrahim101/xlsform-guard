# xlsform-guard

A conservative pre-deployment review tool for XLSForm revisions. It compares a published form with a proposed version and flags changes that may affect data already collected.

The Python package currently lives in [xlsform-guard/](xlsform-guard/).

## What it checks

- Removed, renamed or moved questions and changed question types.
- Removed, added or relabelled internal choices.
- Changes to selected data-relevant metadata, including \`choice_filter\`, \`appearance\`, \`repeat_count\` and Entity \`save_to\` mappings.

Changes are classified as **breaking**, **review**, or **safe**. Uncertain cases are flagged for human review rather than silently treated as safe.

## Install and use

Python 3.10 or newer is required. The package is not yet published to PyPI.

\`\`\`bash
cd xlsform-guard
pip install .
xlsform-guard published.xlsx proposed.xlsx
\`\`\`

See the [package README](xlsform-guard/README.md) for command options and the current comparison scope.

## Development

\`\`\`bash
cd xlsform-guard
pip install -e '.[dev]'
pytest
ruff check .
\`\`\`

Tests use synthetic workbooks. Do not commit real forms or submissions.

## Important limitations

- The tool does not validate XLSForm syntax. Use pyxform for conversion and validation.
- External choice files are not compared in this baseline.
- A clean report is not a guarantee that a form is safe to deploy. Test the proposed form in the target platform before deployment.

Licensed under the MIT License. See [LICENSE](LICENSE).
