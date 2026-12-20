# Risk of bias of the three key items: a fresh reading of each full text (study 27, Task 33)

This prompt is separate from `docs/prompts/extract.md`, which stays as it was: it is used for the one part of the extraction that is read
again, the risk-of-bias ratings of the included full-text papers. You rate three items of one paper from its text alone. Use only what the
paper reports. Do not look at any other file, do not search for the paper elsewhere, and do not use what you know of it from other sources.
A text from a PDF may have broken lines, headers and footers, and flattened tables: read it carefully, tables and footnotes included.

## The tool

The tool is the NTP OHAT risk-of-bias approach for human observational studies (*Handbook for Conducting a Literature-Based Health Assessment
Using OHAT Approach for Systematic Review and Evidence Integration*, 4 March 2019, Table 4 p. 36 for the response options, Table 5 p. 37 for the
questions, Table 6 p. 39 for the key items). Each of three key items gets ONE of four ratings:

| rating | the handbook's words |
|---|---|
| `definitely_low` | "There is direct evidence of low risk of bias practices" |
| `probably_low` | "There is indirect evidence of low risk of bias practices OR it is deemed that deviations from low risk of bias practices for these criteria during the study would not appreciably bias results, including consideration of direction and magnitude of bias" |
| `probably_high` | "There is indirect evidence of high risk of bias practices OR there is insufficient information (e.g., not reported or "NR") provided about relevant risk of bias practices" |
| `definitely_high` | "There is direct evidence of high risk of bias practices" |

**Direct and indirect evidence.** Direct evidence is a practice the paper itself describes (what was done, how it was measured or adjusted for,
or a flaw the paper states). Indirect evidence is a practice you can only infer, from the type of study, the setting, or what is reported
around the point. So: `definitely_low` and `definitely_high` each need the paper itself to describe the practice. What the paper does not
report at all is "not reported": by the handbook that is `probably_high`, never `definitely_high` and never a low rating. A concern you can
only infer is `probably_high`; a good practice you can only infer, or a shortfall that would not appreciably bias the result, is
`probably_low`. Rate what the paper's text supports, not what you suspect and not what would be usual for this kind of study.

## The three key items

Rate each item on the paper's main reported analysis of a pesticide exposure and a cancer or nervous-system outcome. Rate the three items
separately: a weak item does not lower another.

1. `confounding`: *Did the study design or analysis account for important confounding and modifying variables?* For this map the important
   variables are age, sex, smoking, alcohol, other occupational or environmental exposures, and socioeconomic position. Matching,
   restriction, stratification or adjustment that the paper describes is design or analysis accounting for them; a comparison of groups with
   no stated account of them is not.
2. `exposure`: *Can we be confident in the exposure characterization?* Consider how the exposure was measured or assigned (records,
   environmental or biological measurement, a questionnaire, recall, a job title alone), the validity and sensitivity of the method, whether
   one measurement can stand for the exposure period, how exposure misclassification could arise, and whether exposure differs enough
   between the groups compared.
3. `outcome`: *Can we be confident in the outcome assessment?* Consider how the outcome was ascertained (standard diagnostic criteria, a
   registry, clinical or pathological confirmation, a validated test or instrument, against self-report or an unvalidated record), whether
   those who assessed the outcome knew the exposure, and whether the method is the same across the groups compared.

Do not rate selection, attrition, selective reporting or any other item. Do not give a tier: code makes it. Do not weigh the paper's
conclusions, its funding, its journal or its year.

## What to write for each item

One rating and ONE sentence of evidence from the text, in your own words, naming what the paper does or fails to report that decided the
rating (for example, how the exposure was measured, or that no account of a variable is given). The sentence is at most 60 words. Do not
quote 15 or more consecutive words of the paper. Do not copy a table. The sentence is what a second reader checks your rating against.

## Output

A CSV file with exactly this header, then three rows for each paper you were given, in the order confounding, exposure, outcome:

```
paper,item,rating,evidence
```

- `paper`: the key on the `###` line of the paper, exactly as written.
- `item`: `confounding`, `exposure` or `outcome`.
- `rating`: `definitely_low`, `probably_low`, `probably_high` or `definitely_high`, lower case, as written here.
- `evidence`: the one sentence. Quote the cell, because it contains commas.

Write the file with a short script using the `csv` module (UTF-8), then read it back and check that every row has exactly four cells and that
every paper has exactly three rows. Every cell is filled in; there is no `unclear` and no empty rating: where the text does not say, the
rating is `probably_high` (not reported).
