"""Pure risk policies. Weights are integer tenths to keep threshold checks exact."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal


@dataclass(frozen=True, slots=True)
class RiskDecision:
    triggered_rules: tuple[str, ...]
    points: int

    @property
    def manual_review(self) -> bool:
        return self.points >= 5

    @property
    def decision(self) -> Literal["PASS", "MANUAL_REVIEW"]:
        return "MANUAL_REVIEW" if self.manual_review else "PASS"

    @property
    def composite_score(self) -> float:
        return self.points / 10


@dataclass(frozen=True, slots=True)
class TransferPolicy:
    large_amount: Decimal
    new_destination_min: Decimal
    repeated_count: int

    def evaluate(self, amount: Decimal, *, new_destination: bool, recent: int) -> RiskDecision:
        rules = []
        points = 0
        if amount >= self.large_amount:
            rules.append("LARGE_AMOUNT")
            points += 5
        if new_destination and amount >= self.new_destination_min:
            rules.append("NEW_DESTINATION")
            points += 3
        if recent >= self.repeated_count:
            rules.append("REPEATED_ATTEMPTS")
            points += 3
        return RiskDecision(tuple(rules), points)


@dataclass(frozen=True, slots=True)
class SupportPolicy:
    threshold: Decimal
    alert: Decimal

    def evaluate(
        self,
        *,
        request_type: str,
        spoof_score: Decimal | None,
        assessment_status: str,
        has_open_ticket_case: bool,
    ) -> RiskDecision:
        rules = []
        points = 0
        if assessment_status == "COMPLETED" and spoof_score is not None:
            if spoof_score >= self.alert:
                rules.append("AUDIO_HIGH_SUSPICION")
                points += 10
            elif spoof_score >= self.threshold:
                rules.append("AUDIO_SUSPICION")
                points += 5
        elif assessment_status in {"UNAVAILABLE", "INSUFFICIENT_QUALITY", "INVALID_AUDIO"}:
            rules.append(f"AUDIO_{assessment_status}")

        if request_type in {"RAISE_LIMIT", "RELEASE_HELD"}:
            rules.append("SENSITIVE_REQUEST_TYPE")
            points += 3
        elif request_type == "UPDATE_CONTACT":
            points += 2
        if has_open_ticket_case:
            rules.append("OPEN_CASE_EXISTS")
            points += 2
        return RiskDecision(tuple(rules), points)
