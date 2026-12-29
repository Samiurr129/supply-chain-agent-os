def test_hybrid_search_finds_hydrogen_doc(box):
    hits = box.retriever.search("hydrogen readiness SME refuelling", k=3)
    assert hits and hits[0]["chunk"].doc_id == "hydrogen-freight-readiness"

def test_answer_has_citations(box):
    out = box.retriever.answer("What is safety stock and reorder point?")
    assert not out["refused"] and out["citations"]

def test_refuses_weak_evidence(box):
    out = box.retriever.answer("quantum chromodynamics lattice gauge theory")
    assert out["refused"] and out["citations"] == []
