# Roadmap and starter issues

## Completed in the current development branch

- Compare `choice_filter`, `appearance` and `repeat_count`, flagging changes for human review.
- Compare Entity `save_to` mappings and flag changed mappings for human review.
- Add synthetic regression tests for changed and unchanged metadata.
- Add GitHub Actions CI for tests and Ruff across Python 3.10–3.13.
- Compare external choice CSV datasets for `select_one_from_file` and `select_multiple_from_file`, with conservative change classifications and explicit handling of unsupported or invalid sources.
- Validate CSV references and resolved paths, including regression coverage for directory traversal and symlink escapes.
- Cover malformed CSV row widths and quoting, external CSV byte and row limits, invalid UTF-8, BOM-prefixed and whitespace-padded headers, quoted commas and embedded newlines, empty required choice fields, Unicode-normalized duplicate values, whitespace restrictions for `select_multiple_from_file`, and XLSX ZIP unpacked-size limits.
- Document the checked subset of ODK and KoboToolbox external-choice behaviour, distinguish platform documentation from tool-specific safety rules, and identify unsupported XML/GeoJSON formats.

## Next

1. Add further adversarial cases for platform-specific CSV edge conditions and review the remaining filesystem and archive-handling assumptions.
2. Verify remaining compatibility rules against current ODK Central and KoboToolbox documentation, including platform-specific edge cases.
3. Add realistic synthetic ODK and KoboToolbox examples and exercise them against supported converters where feasible.
4. Package as a GitHub Action.
5. Publish to PyPI only after compatibility and security review.
6. Add user-facing examples and a documented support policy.

Changes that are platform-specific or not yet verified must remain review warnings. Do not claim a change is safe or breaking without documented evidence.
