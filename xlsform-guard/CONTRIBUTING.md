# Contributing

1. Open an issue describing the form change and how your server treats it.
2. `pip install -e '.[dev]'`
3. Add a test with a synthetic form, then the fix.
4. Run `pytest` and `ruff check .`, and open a pull request.

Rules live in `src/xlsform_guard/diff.py`. A rule change needs a source (documentation link or a reproduction).

Do not attach real forms or data to issues.
