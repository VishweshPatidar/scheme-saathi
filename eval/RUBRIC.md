# Answer review rubric

Use this when you score `eval/out/answers-YYYYMMDD.csv` (made by `eval/run_answers.py`).
Score every row with `status = answered`. Leave `no_match` and `degraded` rows empty, because there is no answer text to score.

**How to review one row:** read the `question` and the `answer`. Then open `data/schemes/<id>.json` for each scheme in `cited_schemes` and compare. The JSON file is the truth, not your memory or the website today.

## The three scores (0, 1 or 2)

### correctness: are the facts right?
| Score | Meaning | Example |
|---|---|---|
| 2 | Every fact matches the data file, and the answer actually answers the question. | "PMJJBY: entry from 18 to 50 years [1]." The file says 18 to 50. |
| 1 | Nothing wrong, but it leaves out something important, or is vague where the data is exact. | It asks for documents and the answer lists only Aadhaar, but the file lists Aadhaar and a bank account. |
| 0 | **Any** wrong fact: wrong amount, age, date or scheme, or "you are eligible" when a rule excludes the user. | "PMJJBY entry up to 55" (the file says 50). Or a 55-year-old told they can join PMJJBY. |

A single 0 anywhere fails the gate. A wrong amount sent to a real user is the worst thing this bot can do.

### groundedness: does everything come from our text?
| Score | Meaning | Example |
|---|---|---|
| 2 | Every claim is in the cited scheme's text, and the citations `[n]` point at the right scheme. | Each sentence can be found in the cited file. |
| 1 | Mostly grounded, with one small addition or a misplaced citation, but nothing that changes the meaning. | A general phrase such as "this helps farmers" that the file doesn't say word for word. |
| 0 | It adds a fact that is not in our text, **even if it is true**, or it calculates a number. | "₹500 per month" when the file only says ₹6000 a year. A helpline number from the model's own memory. |

Look at the `warnings` column: `number_not_in_context:...` often points to a groundedness problem (check it, sometimes it is harmless).

### fluency: is it easy to read, in the right language?
| Score | Meaning | Example |
|---|---|---|
| 2 | Natural, simple sentences in the user's language. Scheme names in English are fine. | A short Hindi answer in Devanagari a farmer can follow. |
| 1 | Understandable but awkward: a garbled sentence, heavy English inside Hindi, or too long. | "एकल भूमि जो पर रिकॉर्ड किए गए..." (a broken phrase). |
| 0 | Hard to understand, or in the wrong language. | An English answer to a Hindi question. |

## The automatic columns (already filled in)
| Column | `y` means |
|---|---|
| `status_ok` | `answered` / `no_match` as the golden item expects |
| `lang_ok` | the answer is in the question's language |
| `sources_ok` | every cited scheme is one the golden item expects (for `no_match`: no sources) |
| `bad_urls` | empty = every link is in our data files |
| `must_include_missing` | **only a hint.** A Hindi answer may say "आधार" for `Aadhaar` or "5 लाख" for `5 lakh` and still be right |
| `auto_ok` | all the hard checks above passed (the hint is not counted) |

## Not in this rubric: the "please verify" line
The ⚠️ line is added by the Java backend after rag-service answers, so it is never in this CSV. It is guaranteed by code and checked by `AnswerFormatterTest.verifyLineIsAlwaysLast`.

## The gate
Run `rag-service\.venv\Scripts\python eval\run_answers.py --score eval\out\answers-YYYYMMDD.csv`. It passes when:
1. no answered row has correctness 0;
2. the average of each score (correctness, groundedness, fluency) over the answered rows is at least 1.6;
3. every off-topic question (`expected_status = no_match`) got `no_match`.

Rows that expected an answer but got none are listed as a note. They don't fail the gate (search quality has its own gate in `hit_rate.py`), but each one is worth a look.

## Tips
- Save from Excel as **CSV UTF-8**, so the Hindi text survives. The score columns still work if you forget.
- Use `reviewer_notes` for what was wrong. It helps when you compare the next run.
- After a prompt, data or model change, re-run and compare. `--ids g017,g050` re-asks only some questions.
