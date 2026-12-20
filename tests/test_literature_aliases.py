"""DEV-13: the 43 pesticide names that the adjudicated rows printed and no table placed, and the guard that keeps the next one from
dropping out of the evidence map unseen (an unplaced name makes its pesticide look unstudied and inflates the primary measure)."""
import importlib

import pandas as pd
import pytest

from pem.names import resolve
from test_reconcile_runner import assoc_row, make_root, paper_row

rec = importlib.import_module("09_reconcile")

# The 43 strings as the returned adjudication rows print them (data_raw is git-ignored, so the list is held here).
THE_43 = [
    "chemicals used or formed in quinalphos manufacture", "MIPC 50 WP", "organophosphate and carbamate pesticides",
    "insecticides and pesticides", "\u03b2-hexachlorocyclohexane", "mixture of pesticides", "combination of pesticides", "pp'-DDE",
    "endosulfan-I", "endosulfan-II", "p',p' dichloro diphenyl trichloroethane (DDT)",
    "p'p' dichloro diphenyl dichloroethane (DDD)", "delta-hexachlorocyclohexane (dHCH)", "heptachlor epoxide A (HTEA)",
    "cholinesterase-inhibiting pesticides", "\u03b3HCH", "Endosulfan-II", "p'p'DDT", "p'p' DDD", "o'p'DDT", "total OCPs",
    "total hexachlorocyclohexane", "Rift", "Round up", "Matador", "Topic", "Leader", "heptachlor epoxide B", "endosulfan-1",
    "endosulfan-2", "pirimiphos", "pesticide/insecticide/fungicide", "Dimethylphosphate (DMP)", "Methamidophos (Acephate)",
    "Aminomethyl Phosphonic Acid", "Paraoxon methyl", "Phorate sulfoxide", "Phorate sulfone", "Alpha HCH", "Beta HCH", "Delta HCH",
    "Gamma HCH", "Vinclozolin",
]
# The two strings an adjudicator had normalised to p,p'-DDT / p,p'-DDE; the abstract prints modifier primes (U+02B9).
PRINTED_PRIMES = ["p\u02b9p\u02b9-DDT", "p\u02b9p\u02b9-DDE"]


def test_there_are_43_distinct_names():
    assert len(THE_43) == 43 and len(set(THE_43)) == 43


@pytest.mark.parametrize("name", THE_43 + PRINTED_PRIMES)
def test_every_name_the_adjudicated_rows_printed_now_resolves(name):
    assert resolve(name).level != "unresolved", name


def test_the_printed_modifier_prime_spellings_map_to_ddt():
    for name in PRINTED_PRIMES:
        r = resolve(name)
        assert (r.level, r.active) == ("molecule", "ddt"), name


@pytest.mark.parametrize("name", ["Gamma HCH", "\u03b3HCH", "gamma HCH"])
def test_gamma_hch_is_lindane_and_never_the_hch_parent(name):
    r = resolve(name)
    assert (r.level, r.active) == ("molecule", "lindane")
    assert r.active != "hch"


@pytest.mark.parametrize("name", ["Alpha HCH", "Beta HCH", "Delta HCH", "\u03b2-hexachlorocyclohexane",
                                  "delta-hexachlorocyclohexane (dHCH)", "total hexachlorocyclohexane"])
def test_the_other_hch_isomers_and_the_total_go_to_the_hch_parent(name):
    assert resolve(name).active == "hch"


def test_total_ocps_is_the_class_never_a_molecule():
    r = resolve("total OCPs")
    assert (r.level, r.active, r.cls) == ("class", None, "organochlorine")


@pytest.mark.parametrize("name", ["combination of pesticides", "mixture of pesticides", "insecticides and pesticides",
                                  "pesticide/insecticide/fungicide", "chemicals used or formed in quinalphos manufacture",
                                  "cholinesterase-inhibiting pesticides", "organophosphate and carbamate pesticides"])
def test_collective_phrases_are_unspecified(name):
    r = resolve(name)
    assert (r.level, r.active, r.cls) == ("unspecified", None, None)


@pytest.mark.parametrize("name", ["Leader", "Matador", "Rift", "Topic", "Vinclozolin"])
def test_a_brand_name_with_no_verified_indian_source_is_unspecified_not_a_guessed_molecule(name):
    assert resolve(name).level == "unspecified"


def test_round_up_follows_roundup_and_carries_a_source():
    assert resolve("Round up").active == resolve("Roundup").active == "glyphosate"
    from pem import names
    assert len(names._aliases()["round up"]["source"]) >= 60


def test_class_level_names_are_not_cleared_to_a_molecule():
    for name, cls in {"pirimiphos": "organophosphate", "Dimethylphosphate (DMP)": "organophosphate", "MIPC 50 WP": "carbamate"}.items():
        r = resolve(name)
        assert (r.level, r.active, r.cls) == ("class", None, cls), name


def test_metabolites_go_to_their_parent():
    for name, active in {"heptachlor epoxide A (HTEA)": "heptachlor", "heptachlor epoxide B": "heptachlor", "Phorate sulfone": "phorate",
                         "Phorate sulfoxide": "phorate", "Paraoxon methyl": "parathion-methyl",
                         "Aminomethyl Phosphonic Acid": "glyphosate", "Methamidophos (Acephate)": "methamidophos"}.items():
        r = resolve(name)
        assert (r.level, r.active) == ("molecule", active), name


# ---- the guard ---------------------------------------------------------------------------------------------------------

def _unresolved(*rows):
    return pd.DataFrame(rows, columns=["record_id", "paper", "pesticide_as_named", "outcome_group"])


def test_the_guard_passes_an_empty_table_and_fails_naming_every_offending_string():
    rec.check_names_placed(_unresolved())
    table = _unresolved(("pmid:1 | zz-9 | x", "pmid:1", "Compound ZZ-9", "x"), ("pmid:2 | qq | x", "pmid:2", "Brand QQ", "x"))
    with pytest.raises(ValueError) as err:
        rec.check_names_placed(table)
    text = str(err.value)
    assert "Compound ZZ-9" in text and "Brand QQ" in text and "pmid:1" in text and "pmid:2" in text


def test_the_step_refuses_a_name_that_does_not_resolve_and_writes_nothing(tmp_path):
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1", "DDT"), paper_row("pmid:2", population="Pop 2"),
              assoc_row("pmid:2", "Fictional Trade Name XZ-9")]
    root = make_root(tmp_path, agreed=agreed)
    with pytest.raises(ValueError, match="Fictional Trade Name XZ-9"):
        rec.build(root)
    assert not (root / "data" / "extraction" / "records.csv").exists()


def test_the_step_runs_when_the_name_has_an_alias_row(tmp_path):
    agreed = [paper_row("pmid:1"), assoc_row("pmid:1", "Gamma HCH"), assoc_row("pmid:1", "total OCPs")]
    root = make_root(tmp_path, agreed=agreed)
    assert rec.build(root)["unresolved_rows"] == 0


@pytest.mark.parametrize("name, level, cls", [("organophosphorous insecticides", "class", "organophosphate"), ("total OP residues", "class", "organophosphate"),
                                              ("Baytex-1000", "unspecified", None)])
def test_the_three_names_the_arm_left_unplaced_are_placed_by_dev_13s_rules(name, level, cls):
    """DEV-28 (M-3): a group term goes to its class, never a member; a trade name with no verified Indian registration source goes to unspecified, never guessed."""
    r = resolve(name)
    assert (r.level, r.active, r.cls) == (level, None, cls)
