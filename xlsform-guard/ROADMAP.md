# Roadmap and starter issues

## Completed in the current development branch

- Compare `choice_filter`, `appearance` and `repeat_count`, flagging changes for human review.
- Compare Entity `save_to` mappings and flag changed mappings for human review.
- Add synthetic regression tests for changed and unchanged metadata.
- Add GitHub Actions CI for tests and Ruff across Python 3.10–3.13.

## Next

1. Compare external choice CSV files safely, with explicit file-reference rules.
2. Add regression fixtures based on synthetic ODK and KoboToolbox forms.
3. Verify each compatibility rule against current ODK Central and KoboToolbox documentation.
4. Package as a GitHub Action.
5. Publish to PyPI after compatibility and security review.
6. Add user-facing examples and a documented support policy.

Changes that are platform-specific or not yet verified must remain review warnings. Do not claim a change is safe or breaking without documented evidence.
