import pytest

from app.retrieval import BM25, HybridRetriever, content_tokens, tokenize


def top_doc(retriever, query):
    res = retriever.search(query, top_k=5)
    return res["results"][0]["filename"] if res["results"] else None


def test_tokenize_and_content_tokens():
    toks = tokenize("What is the API rate limit for Growth?")
    assert "rate" in toks and "limit" in toks and "growth" in toks
    ct = content_tokens("What is the API rate limit for Growth?")
    assert "novadesk" not in ct
    assert "the" not in ct and "is" not in ct


def test_bm25_scores_relevant_higher():
    docs = ["NovaDesk API rate limit is 120 requests per minute", "NovaDesk was founded in 2019 in Cape Town"]
    bm = BM25(docs)
    scores = bm.scores("rate limit Growth plan")
    assert scores[0] > scores[1]


@pytest.mark.parametrize("query,expected_doc", [
    ("What is the API rate limit for the Growth plan?", "03-api-and-integrations.md"),
    ("What does the Growth plan cost per agent per month on annual billing?", "02-pricing-and-billing.md"),
    ("When is the weekly maintenance window?", "05-support-and-sla.md"),
    ("What CSAT score did NovaDesk customers give in Q4?", "07-customer-feedback-q4.md"),
    ("What encryption standards protect data at rest and in transit?", "04-security-and-compliance.md"),
    ("How long is the guided onboarding for Scale customers?", "05-support-and-sla.md"),
])
def test_hybrid_retrieval_hits_expected_document(sample_ws, query, expected_doc):
    assert top_doc(sample_ws.retriever, query) == expected_doc


def test_no_match_query_returns_no_results(sample_ws):
    res = sample_ws.retriever.search("zzzzqqq xxyyzz nonsenseword", top_k=5)
    assert res["results"] == []
    assert res["top_bm25"] == 0 and res["top_tfidf"] == 0


def test_coverage_high_for_answerable_low_for_unknown(sample_ws):
    good = sample_ws.retriever.search("What is the API rate limit for the Growth plan?", top_k=5)
    bad = sample_ws.retriever.search("What is the salary of NovaDesk's CEO?", top_k=5)
    assert good["coverage"] >= 0.8
    assert bad["coverage"] < 0.34
