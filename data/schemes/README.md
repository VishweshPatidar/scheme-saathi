# Writing scheme files

One file per scheme: `data/schemes/<id>.json`. The bot answers **only** from these files, so every fact must come from an official source that you checked yourself.

## Steps
1. Copy `_template.json` to `<id>.json`, for example `pm-kisan.json`. The `id` inside must match the file name.
2. Fill every field from the official website or official guidelines. Delete optional lines you have no source for. Never guess.
3. Validate:
   ```powershell
   cd D:\PROJECTS\scheme-saathi\rag-service
   .\.venv\Scripts\python -m ingest.validate ..\data\schemes
   ```
   Expected: `OK 1 scheme(s)`. Any `ERROR` line names the file and the field to fix.

## Drafts from Claude
Claude can draft a file from official pages you name. The draft is saved as `_draft-<id>.json`, so the validator skips it and it can never reach the bot.
1. Check every field against the page Claude cites for it. Fix or delete anything you can't confirm.
2. Set `last_verified` to today's date (Claude leaves it empty).
3. Rename the file to `<id>.json` and run the validator.

## Fields
| Field | Required | Rule |
|---|---|---|
| `id` | yes | lowercase words joined by hyphens, same as the file name |
| `name.en` / `name.hi` | `en` yes | official names |
| `aliases` | no | other names people type, in English, Hindi and Hinglish (e.g. "pm kisan", "किसान सम्मान निधि"); they help the bot find the scheme |
| `level` | yes | `central` or `state` |
| `state_code` | for state schemes | two capital letters, e.g. `MP`; `null` for central schemes |
| `categories` | yes, at least one | e.g. `agriculture`, `education`, `health`, `housing`, `women` |
| `target` | no | coarse hints only (`occupation`, `gender`, `min_age`, `max_age`); used to hide schemes someone clearly cannot get, never to decide eligibility |
| `sections.eligibility`, `benefits`, `how_to_apply` | yes | non-empty text from the source |
| `sections.overview`, `exclusions`, `documents` | no | add when the source has them |
| `faq` | no | only questions answered on an official page |
| `sources` | yes, at least one | `https` URL on a `gov.in` or `nic.in` domain, page title, date you read it |
| `enrolment` | no | only when an official page says or suggests new applications are **not** accepted: `status` (`closed` or `uncertain`), `evidence` (the exact official sentence), `source_url` (must be one of `sources`), `checked` (date you checked); a warning appears after 90 days. Leave it out otherwise |
| `last_verified` | yes | date you last checked every fact; a warning appears after 180 days |

## Rules
- Copy amounts, dates and limits **exactly** as the source states them.
- Use official sources only: no news sites, blogs or videos. If an official source is outside `gov.in`/`nic.in`, add `"allow_non_gov": true` to that source.
- Unknown keys are errors, so a typo such as `eligiblity` is caught.
- Files starting with `_` (like the template) are skipped.
- Save files as UTF-8 so Hindi text stays correct.
