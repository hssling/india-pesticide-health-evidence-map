# Verifying extracted estimates and directions (study 27)

Model: `claude-sonnet-5-5`, in a session that took no part in the extraction.

You are given a batch of extracted association rows (`record_id, paper, pesticide_as_named, outcome_text,
effect_measure, estimate, ci_low, ci_high, direction`) and, for each paper, its full text (or its abstract, where the
paper is marked `abstract_only`). Check every row against the paper itself, one row at a time, without assuming the
extraction is right.

For each row decide whether the extracted value of each of these fields matches what the paper reports for that
pesticide and outcome: `effect_measure`, `estimate`, `ci_low`, `ci_high`, `direction`. Numbers match if they are the same
as printed (1.8 and 1.80 are the same; 1.83 and 1.8 are not). `direction` follows the definitions in
`docs/prompts/extract.md` (`positive`, `null`, `inverse`, `mixed`, `not_reported`), including its tie-break: the printed
confidence interval decides, and only where there is none do the authors' words. Do not change the `direction_rule` column;
if it is wrong for the row (it says `authors` where the paper prints an interval, or `interval` where it prints none), say so
in `where`.

**Output:** a CSV file with the header `record_id,paper,verdict,field,extracted,paper_value,where`, one row per input
row. `verdict` is `ok` (all five fields match: leave `field, extracted, paper_value` empty and give in `where` the
table or sentence you checked), or `wrong` (write one row for each field that does not match, with the extracted value,
the value the paper reports, and in `where` the table, figure or sentence, e.g. "Table 3, row 2"). Use `unverifiable`
for a row whose value cannot be found in the text you were given (say why in `where`). Report what the paper states;
do not recompute or correct values, and do not comment on the study's quality or on what the exposure does.
