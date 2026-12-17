# Grouping study-population labels (study 27)

Model: `claude-sonnet-5-5`. One session, after extraction and before reports are linked.

Two independent readers (`claude-sonnet-5-5` and `claude-haiku-5-5`) each wrote a `population` label for every paper with
`docs/prompts/extract.md`. The same population can have been given different labels in different papers (a different
spelling, a different first author, a follow-up report with later years). You are given a table of the distinct labels,
one row per paper: `paper, population, first_author, state, period, n_total, report_type`.

Decide which labels name **the same study population**: the same people recruited in the same place over the same
years, whatever the report (a main paper, a follow-up of the same cohort, a conference abstract of it). Two papers from
the same research group or the same State are not the same population unless the recruitment, place and years match.
When the evidence is thin (a different sample size, a different place, years that do not overlap), keep them apart.

**Output:** a CSV file with the header `paper,population,group,reason`, one row per input paper. Papers of one
population share a `group` value (any short label, for example `G012`); every other paper has a group of its own. In
`reason`, one short sentence for each paper that shares a group (what matches: place, years, recruitment, sample size).
Do not merge on the pesticide or the outcome. Do not judge the papers' quality or what the exposure does.
