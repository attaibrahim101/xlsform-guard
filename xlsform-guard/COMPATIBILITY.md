# External choice compatibility notes

Last checked: 28 December 2026

This document records the subset of external-choice behaviour checked against the official ODK and KoboToolbox documentation. It is not a platform certification or a substitute for testing a form in its target server and client.

## Verified behaviour

| Capability | ODK documentation | KoboToolbox documentation | xlsform-guard |
|---|---|---|---|
| `select_one_from_file` | Supported | Supported | CSV comparison supported |
| `select_multiple_from_file` | Supported | Supported | CSV comparison supported |
| Default choice-value column | `name` | `name` | Uses `name` |
| Default display-label column | `label` | `label` | Uses `label` |
| Custom value and label columns | Supported through `parameters` | Supported through `parameters` | Supports `value` and `label` |
| Additional CSV columns | Can be used in choice filters and expressions | External choice files support additional columns | Preserved and changes are flagged for review |
| Spaces in select-multiple choice names | ODK says names must not contain spaces | Not independently confirmed in the cited Kobo page | Rejected for `select_multiple_from_file` |
| XML and GeoJSON external datasets | Supported | Supported | Explicitly unsupported, reported rather than silently ignored |

## Important boundaries

- ODK and KoboToolbox both document CSV, XML and GeoJSON external choice sources. This release compares CSV only. It does not claim full external-dataset compatibility.
- The local comparison tool resolves a referenced CSV beside the workbook or in a sibling `media/` directory. This is a local analysis rule. It does not emulate the process of uploading or attaching a file to an ODK or KoboToolbox project.
- The tool treats removed external choice values as breaking and treats additions, relabels, row-property changes and ordering changes as review items. These are conservative review classifications, not guarantees about whether a particular platform will accept a form or preserve existing submissions.
- Duplicate values, malformed files, missing files, ambiguous file locations, and unsafe paths are reported as invalid or unavailable rather than treated as unchanged.
- A successful comparison does not validate XLSForm syntax, server deployment, client rendering, choice-filter expressions, or the effect of a changed external dataset on previously collected submissions.

## Official references

- ODK, [Form Datasets: building selects from CSV files and other external datasets](https://docs.getodk.org/form-datasets/).
- KoboToolbox, [Selecting options from an external file in XLSForm](https://support.kobotoolbox.org/select_from_file_xls.html).
- KoboToolbox, [Adding choice filters in XLSForm](https://support.kobotoolbox.org/choice_filters_xls.html).

Recheck these references when changing compatibility rules. If a rule is not clearly documented for a platform, keep the result at review level and explain the uncertainty.
