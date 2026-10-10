"""Teste rapide, fără descărcări: rulați cu `pytest`."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from second_reader.data import Document, Entity, parse_pubtator  # noqa: E402
from second_reader.evaluate import error_analysis, evaluate  # noqa: E402
from second_reader.models.dictionary import DictionaryModel  # noqa: E402
from second_reader.text import bio_tags, spans_from_bio, tokenize  # noqa: E402

SAMPLE = """1|t|Cisplatin causes nephrotoxicity.
1|a|No association was found between cisplatin and hearing loss.
1\t0\t9\tCisplatin\tChemical\tD002945
1\t17\t31\tnephrotoxicity\tDisease\tD007674
1\t66\t75\tcisplatin\tChemical\tD002945
1\t80\t92\thearing loss\tDisease\tD034381
1\tCID\tD002945\tD007674

2|t|Colon cancer patients.
2|a|Patients with colon cancer were studied.
2\t0\t12\tColon cancer\tSpecificDisease\tD003110
2\t37\t49\tcolon cancer\tSpecificDisease\tD003110
"""


def test_offsets_match_text():
    docs = parse_pubtator(SAMPLE)
    assert len(docs) == 2
    for doc in docs:
        for e in doc.entities:
            assert doc.text[e.start:e.end] == e.text


def test_ncbi_types_are_unified_and_relations_parsed():
    d1, d2 = parse_pubtator(SAMPLE)
    assert {e.type for e in d2.entities} == {"Disease"}
    assert d1.relations[0].chemical_id == "D002945"


def test_bio_roundtrip():
    doc = parse_pubtator(SAMPLE)[0]
    tokens = tokenize(doc.text)
    back = spans_from_bio(tokens, bio_tags(tokens, doc.entities), doc.text)
    assert [e.key for e in back] == [e.key for e in doc.entities]


def test_evaluate_and_error_categories():
    doc = Document("x", "Colon cancer", "", [Entity(0, 12, "Colon cancer", "Disease")])
    pred = {"x": [Entity(6, 12, "cancer", "Disease")]}
    m = evaluate([doc], pred)
    assert m["strict"]["ALL"]["f1"] == 0.0
    assert m["lenient"]["ALL"]["f1"] == 1.0
    assert [r["category"] for r in error_analysis([doc], pred)] == ["boundary"]


def test_dictionary_longest_match():
    docs = parse_pubtator(SAMPLE)
    model = DictionaryModel().fit(docs)
    found = {e.text.lower() for e in model.predict(docs[1])}
    assert "colon cancer" in found and "patients" not in found


def test_feedback_learns_and_blocks():
    from second_reader.feedback import FeedbackMemory

    doc1 = Document("a", "Smoke and leg cramps were reported.", "")
    accepted = [Entity(10, 20, "leg cramps", "Disease")]
    rejected = [Entity(0, 5, "Smoke", "Disease")]
    mem = FeedbackMemory()
    mem.learn(doc1, accepted, rejected)

    doc2 = Document("b", "Patients reported leg cramps after smoke exposure.", "")
    model_preds = [Entity(35, 40, "smoke", "Disease", score=0.46)]
    out = mem.apply(doc2, model_preds)
    assert [(e.text, src) for e, src in out] == [("leg cramps", "învățat")]
