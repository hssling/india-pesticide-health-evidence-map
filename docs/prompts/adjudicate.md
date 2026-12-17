# Settling extraction disagreements (study 27)

Model: `claude-sonnet-5-5`.

Two independent readers (`claude-sonnet-5-5` and `claude-haiku-5-5`) extracted the same papers with
`docs/prompts/extract.md` (read it first: its columns and rules bind you too). For the papers in your group they
disagree on eligibility, on a value, or on whether a row exists. You are given, for each paper: the list of
disagreements (`key, field, pass1, pass2`; a `key` is the paper, or the paper with the pesticide and outcome group; field
`row` means only one reader wrote that row), both readers' rows, and the full text (or only the abstract, where the
paper's `fulltext_status` is `abstract_only`).

Read the text again and decide.

1. **Log.** For every listed disagreement whose `field` is not `row`, write one row to your log CSV with the header
   `key,field,pass1,pass2,decision,reason`: copy `key, field, pass1, pass2`, put the value you chose in `decision`
   (empty only if the paper gives no value: then write `none`), and in `reason` one short sentence citing where in the
   paper (e.g. "Table 3, breast cancer row: OR 1.8"). Disagreements with field `row` are settled by your rows in step 2.
2. **Settled rows.** For every paper in your pack write ALL its rows (its one paper row and every association row,
   including those both readers agreed on) to your rows CSV, with exactly the header of `docs/prompts/extract.md`. These
   rows replace both readers' rows for that paper. Keep an agreed row as it is unless the text plainly contradicts it; if
   you change one, add a log row with field `agreed:<column>` and the reason.

**Records routed at title and abstract.** A different, shorter task, with its own input: a record that both
title-and-abstract readers excluded and that either excluded for a poisoning reason. You are given its title, its
abstract, and both readers' reasons. Decide only whether it should go on to full text. Write one row per record to a CSV
with the header `id,decision,reason`: `decision` is `include` (go on to the full text) or `exclude`, and an exclusion carries
`acute_poisoning` or `poisoning_sequelae` as its reason, followed by one short sentence citing the abstract (`pem.screen.collect` reads the first word as the code). Chronic or repeated
exposure of people who were tested stays in: include it, whatever the abstract calls the condition. An acute episode, or
survivors' later outcomes, are excluded. When the abstract does not settle it, include. An included record is read again at full
text, where the poisoning rule applies independently.

**Papers routed on poisoning.** Some papers in your pack were stopped by the poisoning rule (`acute_poisoning` or
`poisoning_sequelae`). Each is listed with the words the rule matched (`matched_phrase`) and the rule's code
(`provisional_reason`). Read the paper and decide: people with chronic or repeated occupational or environmental
exposure who were tested stay in, whatever the paper calls their condition ("chronic poisoning", "intoxication",
"toxicity"); an acute poisoning episode as the exposure or outcome, and survivors' later outcomes (delayed neuropathy,
cognitive deficit after poisoning), go out with the matching code. Write one log row with `field` = `eligibility`, your
decision and a reason citing the text. No poisoning exclusion stands without this reading.

**Pesticide names the tables could not place.** Some rows name a pesticide that the code could not resolve to a molecule,
a class or an unspecified phrase (`level` `unresolved`: a trade name, a local name, an unusual spelling). Read the paper
for what it says the product is. If it names the active ingredient, write that name in your log with `field` =
`pesticide_as_named_alias` so that an alias can be recorded. If it identifies only the chemical class, set the row to
`level` `class` and give the class. If neither can be established from the text, set the row to `level` `unspecified`.
Do not guess an active from a trade name you cannot confirm in the paper. The number of rows that end at `class` or
`unspecified` this way is counted and reported.

Decide from the paper only. Do not guess a value the paper does not give; leave it empty. Do not compute a tier: the
code does that from the three risk-of-bias ratings. Never exclude a paper on its language. The paper's reported
associations are what you record; do not add a judgement of your own about what the exposure does.
