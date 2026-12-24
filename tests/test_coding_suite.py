from parkur.engine import BUILTIN, cases
from parkur.scoring import score


def test_coding_suites_scoring():
    tr_by = {c["id"]: c["check"] for _, c in cases(BUILTIN["kod"])}
    en_by = {c["id"]: c["check"] for _, c in cases(BUILTIN["coding"])}

    tr_good = {
        "varsayilan-liste": "Liste korunur.\nCevap: 3",
        "dilimleme": "4 + 6 + 8 = 18.\nCevap: 18",
        "dongu-toplam": "1 + 4 + 3 + 8 + 5 = 21.\nCevap: 21",
        "sinir-hatasi": "A",
        "liste-referans": "B) a ve b aynı liste nesnesine işaret eder",
        "sql-null": "C",
        "having": "D",
        "regex-kod": "C",
        "left-join": "B",
        "ikili-arama": "B",
        "sozluk-arama": "A",
        "cift-dongu": "C",
    }
    tr_bad = {
        "varsayilan-liste": "Cevap: 1",
        "dilimleme": "Cevap: 28",
        "dongu-toplam": "Cevap: 15",
        "sinir-hatasi": "B",
        "liste-referans": "D",
        "sql-null": "A",
        "having": "A",
        "regex-kod": "B",
        "left-join": "A",
        "ikili-arama": "C",
        "sozluk-arama": "C",
        "cift-dongu": "B",
    }
    en_good = {
        "mutable-default": "The default list is reused.\nAnswer: 3",
        "slicing-sum": "4 + 6 + 8 = 18.\nAnswer: 18",
        "loop-total": "1 + 4 + 3 + 8 + 5 = 21.\nAnswer: 21",
        "off-by-one": "A",
        "list-alias": "B",
        "sql-null-en": "C",
        "having-en": "D",
        "regex-code": "C",
        "left-join-en": "B",
        "binary-search": "B",
        "dict-lookup": "A",
        "nested-pairs": "C",
    }
    en_bad = {
        "mutable-default": "Answer: 1",
        "slicing-sum": "Answer: 28",
        "loop-total": "Answer: 15",
        "off-by-one": "B",
        "list-alias": "D",
        "sql-null-en": "A",
        "having-en": "A",
        "regex-code": "A",
        "left-join-en": "A",
        "binary-search": "C",
        "dict-lookup": "C",
        "nested-pairs": "B",
    }

    assert set(tr_good) == set(tr_by) and set(en_good) == set(en_by)
    assert {k: score(tr_by[k], v)[0] for k, v in tr_good.items()} == dict.fromkeys(tr_good, 1.0)
    assert {k: score(tr_by[k], v)[0] for k, v in tr_bad.items()} == dict.fromkeys(tr_bad, 0.0)
    assert {k: score(en_by[k], v)[0] for k, v in en_good.items()} == dict.fromkeys(en_good, 1.0)
    assert {k: score(en_by[k], v)[0] for k, v in en_bad.items()} == dict.fromkeys(en_bad, 0.0)
