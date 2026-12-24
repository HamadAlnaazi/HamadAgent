"""Golden-set accuracy tests for HamadAgent.

Expected answers were computed by hand from data/sample_sales.csv,
never from the agent itself.
"""

from pathlib import Path

from app.agent import answer
from app.tools import profile, read_csv

ROWS = read_csv((Path(__file__).parent.parent / "data" / "sample_sales.csv").read_bytes())


def test_profile_counts():
    info = profile(ROWS)
    assert info["rows"] == 10
    assert len(info["columns"]) == 5
    assert info["missing_values"] == 1


def test_revenue_by_city():
    result = answer(ROWS, "كم مجموع الإيرادات حسب المدينة؟")
    assert result["chart"][0] == {"name": "Riyadh", "total": 10100.0}
    assert result["confidence"] == 90


def test_revenue_by_product():
    result = answer(ROWS, "كم مجموع الإيرادات حسب المنتج؟")
    assert result["chart"][0]["name"] == "Data Course"
    assert result["chart"][0]["total"] == 9000.0


def test_total_revenue():
    result = answer(ROWS, "كم مجموع الإيرادات؟")
    assert "16,600" in result["answer"]


def test_unknown_question_is_honest():
    result = answer(ROWS, "مرحبا")
    assert result["confidence"] == 30
    assert result["chart"] == []


def test_average_and_extremes():
    assert "1,660" in answer(ROWS, "كم معدل الإيرادات؟")["answer"]
    assert "3,600" in answer(ROWS, "وش أكبر إيرادات؟")["answer"]
    assert "500" in answer(ROWS, "وش أقل إيرادات؟")["answer"]


def test_monthly_and_top():
    assert "2026-12" in answer(ROWS, "كم مجموع revenue شهري؟")["answer"]
    result = answer(ROWS, "وش أفضل ١٠ city حسب revenue؟")
    assert result["chart"][0]["name"] == "Riyadh"


def test_suggestions_skip_id_columns():
    from app.tools import profile as make_profile

    rows = [
        {"InvoiceNo": "1", "Quantity": "5", "Country": "UK"},
        {"InvoiceNo": "2", "Quantity": "7", "Country": "France"},
    ]
    suggestions = make_profile(rows)["suggestions"]
    assert suggestions
    assert all("InvoiceNo" not in text for text in suggestions)
