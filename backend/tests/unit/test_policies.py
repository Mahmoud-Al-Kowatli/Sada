from decimal import Decimal as D

import pytest

from app.modules.risk.domain.policies import SupportPolicy, TransferPolicy
from app.shared.domain.money import Money


@pytest.mark.parametrize(
    "amount,new,recent,rules,score",
    [
        ("999.99", True, 2, (), 0),
        ("1000", True, 2, ("NEW_DESTINATION",), 0.3),
        ("4999.99", False, 3, ("REPEATED_ATTEMPTS",), 0.3),
        ("5000", False, 2, ("LARGE_AMOUNT",), 0.5),
        ("1000", True, 3, ("NEW_DESTINATION", "REPEATED_ATTEMPTS"), 0.6),
        ("5000", True, 3, ("LARGE_AMOUNT", "NEW_DESTINATION", "REPEATED_ATTEMPTS"), 1.1),
    ],
)
def test_transfer_thresholds(amount, new, recent, rules, score):
    decision = TransferPolicy(D(5000), D(1000), 3).evaluate(D(amount), new_destination=new, recent=recent)
    assert decision.triggered_rules == rules
    assert decision.composite_score == score
    assert decision.decision == ("MANUAL_REVIEW" if score >= 0.5 else "PASS")


@pytest.mark.parametrize("score,weight", [("0.6499", 0), ("0.65", 5), ("0.8499", 5), ("0.85", 10)])
def test_audio_thresholds(score, weight):
    decision = SupportPolicy(D(".65"), D(".85")).evaluate(
        request_type="UPDATE_CONTACT",
        spoof_score=D(score),
        assessment_status="COMPLETED",
        has_open_ticket_case=False,
    )
    assert decision.points == weight + 2
    assert decision.manual_review == (weight > 0)


@pytest.mark.parametrize("status", ["INVALID_AUDIO", "UNAVAILABLE", "INSUFFICIENT_QUALITY"])
def test_absent_audio_carries_no_weight(status):
    decision = SupportPolicy(D(".65"), D(".85")).evaluate(
        request_type="RELEASE_HELD", spoof_score=None, assessment_status=status, has_open_ticket_case=True
    )
    assert decision.points == 5
    assert decision.triggered_rules == ("AUDIO_" + status, "SENSITIVE_REQUEST_TYPE", "OPEN_CASE_EXISTS")


@pytest.mark.parametrize("value", [0.1, D("1.234"), D("NaN"), D("Infinity"), D("10000000000000000")])
def test_money_invalid(value):
    with pytest.raises(ValueError):
        Money(value, "SAR")


def test_money_is_exact():
    a, b = Money(D(".10"), "SAR"), Money(D(".20"), "SAR")
    assert (a + b).amount == D(".30")
    assert a + b - a == b
    with pytest.raises(ValueError):
        a + Money(D(".10"), "USD")
    with pytest.raises(ValueError):
        Money(D("1"), "usd")
