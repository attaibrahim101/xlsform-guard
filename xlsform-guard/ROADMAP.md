# Roadmap and starter issues

## In progress
- Compare `choice_filter`, `appearance` and `repeat_count` and flag changes for human review.

## Next
1. Compare Entity `save_to` mappings and flag changed mappings for review.
2. Compare external choice CSV files safely, with explicit file-reference rules.
3. Add regression fixtures based on synthetic ODK and KoboToolbox forms.
4. Verify each compatibility rule against current ODK Central and KoboToolbox documentation.
5. Add GitHub Actions CI for tests, linting and supported Python versions.
6. Package as a GitHub Action.
7. Publish to PyPI after compatibility and security review.

Changes that are platform-specific or not yet verified must remain review warnings. Do not claim a change is safe or breaking without documented evidence.
