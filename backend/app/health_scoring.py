""" 
Health scoring engine with transparent, explainable factors.
Implements the weighted scoring algorithm per requirements.

Normalization ranges:
- Avg Session: 5-40 minutes
- Time to Value: 7-90 days
- Tickets (30d): 0-30
- Critical Tickets (90d): 0-5
- SLA Breaches (90d): 0-3
- Days Since QBR: 0-120
"""
from typing import List, Tuple
from datetime import datetime, date, timedelta
import json

from . import models

# Normalization range constants
AVG_SESSION_MIN = 5
AVG_SESSION_MAX = 40
SESSION_METRICS_LOOKBACK_DAYS = 30
TIME_TO_VALUE_MIN = 7
TIME_TO_VALUE_MAX = 90
TICKETS_30D_MAX = 30
CRITICAL_TICKETS_MAX = 5
SLA_BREACHES_MAX = 3
QBR_DAYS_MAX = 120


class HealthFactor:
    """Represents a single factor contributing to health score"""
    def __init__(self, factor: str, impact: float):
        self.factor = factor
        self.impact = round(impact, 1)

    def to_dict(self) -> dict:
        return {"factor": self.factor, "impact": self.impact}


def normalize(value: float, min_val: float, max_val: float, inverse: bool = False) -> float:
    """Normalize value to 0-1 range, optionally reversing higher-is-better."""
    if max_val == min_val:
        return 0.5

    normalized = (value - min_val) / (max_val - min_val)
    normalized = max(0.0, min(1.0, normalized))

    if inverse:
        normalized = 1.0 - normalized

    return normalized


def _average_session_minutes(account: models.Account) -> float | None:
    """Return the mean recorded daily session duration from the last 30 days."""
    cutoff = date.today() - timedelta(days=SESSION_METRICS_LOOKBACK_DAYS)
    recent_metrics = [
        metric
        for metric in (account.daily_metrics or [])
        if metric.date >= cutoff
    ]
    if not recent_metrics:
        return None

    return sum(metric.avg_session_min for metric in recent_metrics) / len(recent_metrics)


def calculate_health_score(account: models.Account) -> Tuple[float, List[HealthFactor], str]:
    """
    Calculate health score with explainable factors.

    Returns:
        (score, top_factors, risk_label)

    Scoring breakdown:
    - Adoption (35%): adoption_ratio (20%), feature_x (10%), weekly_active (5%)
    - Engagement (20%): avg_session (10%), time_to_value (10%)
    - Support (20%): tickets_30d (8%), critical_90d (8%), sla_breach (4%)
    - Advocacy (15%): NPS (15%)
    - CS Process (10%): qbr_recency (5%), onboarding (5%)
    - Commercial Bonus: ±10 points
    """
    factors: List[HealthFactor] = []
    base_score = 0.0

    # ADOPTION (35 points)
    adoption_ratio = account.active_users / max(1, account.seats_purchased)
    adoption_ratio = min(1.2, adoption_ratio)
    adoption_ratio_normalized = min(1.0, adoption_ratio / 1.2)
    adoption_ratio_score = adoption_ratio_normalized * 20
    base_score += adoption_ratio_score

    if adoption_ratio >= 0.9:
        factors.append(HealthFactor("Strong user adoption", adoption_ratio_score))
    elif adoption_ratio < 0.3:
        factors.append(HealthFactor("Low user adoption", adoption_ratio_score - 20))
    else:
        factors.append(HealthFactor("Moderate user adoption", adoption_ratio_score - 10))

    feature_x_score = account.feature_x_adoption * 10
    base_score += feature_x_score
    if account.feature_x_adoption >= 0.7:
        factors.append(HealthFactor("High feature adoption", feature_x_score))
    elif account.feature_x_adoption < 0.3:
        factors.append(HealthFactor("Low feature adoption", feature_x_score - 10))

    weekly_active_score = account.weekly_active_pct * 5
    base_score += weekly_active_score
    if account.weekly_active_pct < 0.3:
        factors.append(HealthFactor("Low weekly engagement", weekly_active_score - 5))

    # ENGAGEMENT & VALUE (20 points)
    # Use actual daily session metrics, not active-user count as a proxy.
    average_session_min = _average_session_minutes(account)
    if average_session_min is None:
        # Missing session data is neutral rather than fabricated.
        avg_session_score = 5
    else:
        avg_session_normalized = normalize(
            average_session_min,
            min_val=AVG_SESSION_MIN,
            max_val=AVG_SESSION_MAX,
        )
        avg_session_score = avg_session_normalized * 10
    base_score += avg_session_score

    if account.time_to_value_days is not None:
        ttv_normalized = normalize(
            account.time_to_value_days,
            min_val=TIME_TO_VALUE_MIN,
            max_val=TIME_TO_VALUE_MAX,
            inverse=True,
        )
        ttv_score = ttv_normalized * 10
        base_score += ttv_score

        if account.time_to_value_days <= 30:
            factors.append(HealthFactor("Fast time to value", ttv_score))
        elif account.time_to_value_days > 60:
            factors.append(HealthFactor("Slow time to value", ttv_score - 10))
    else:
        base_score += 5

    # SUPPORT LOAD & RELIABILITY (20 points)
    tickets_normalized = normalize(
        account.tickets_last_30d, min_val=0, max_val=TICKETS_30D_MAX, inverse=True
    )
    tickets_score = tickets_normalized * 8
    base_score += tickets_score
    if account.tickets_last_30d > 15:
        factors.append(HealthFactor("High ticket volume", tickets_score - 8))
    elif account.tickets_last_30d == 0:
        factors.append(HealthFactor("Zero support tickets", tickets_score))

    critical_normalized = normalize(
        account.critical_tickets_90d,
        min_val=0,
        max_val=CRITICAL_TICKETS_MAX,
        inverse=True,
    )
    critical_score = critical_normalized * 8
    base_score += critical_score
    if account.critical_tickets_90d > 2:
        factors.append(HealthFactor("Multiple critical issues", critical_score - 8))

    sla_normalized = normalize(
        account.sla_breaches_90d,
        min_val=0,
        max_val=SLA_BREACHES_MAX,
        inverse=True,
    )
    sla_score = sla_normalized * 4
    base_score += sla_score
    if account.sla_breaches_90d > 1:
        factors.append(HealthFactor("SLA breaches", sla_score - 4))

    # ADVOCACY (15 points)
    if account.nps is not None:
        nps_normalized = (account.nps + 100) / 200
        nps_score = nps_normalized * 15
        base_score += nps_score
        if account.nps >= 50:
            factors.append(HealthFactor("Promoter NPS", nps_score))
        elif account.nps < 0:
            factors.append(HealthFactor("Detractor NPS", nps_score - 15))
    else:
        base_score += 7.5

    # CS PROCESS HYGIENE (10 points)
    if account.qbr_last_date:
        days_since_qbr = (date.today() - account.qbr_last_date).days
        qbr_normalized = normalize(
            days_since_qbr, min_val=0, max_val=QBR_DAYS_MAX, inverse=True
        )
        qbr_score = qbr_normalized * 5
        base_score += qbr_score
        if days_since_qbr > 90:
            factors.append(HealthFactor("Overdue QBR", qbr_score - 5))
    else:
        base_score += 0
        factors.append(HealthFactor("No QBR history", -5))

    if account.onboarding_phase and account.time_to_value_days and account.time_to_value_days > 30:
        base_score += 0
        factors.append(HealthFactor("Extended onboarding", -5))
    else:
        base_score += 5

    # COMMERCIAL SIGNAL (Bonus ±10 points)
    commercial_bonus = 0.0
    if account.expansion_oppty_dollar > 0 and account.arr > 0:
        expansion_ratio = account.expansion_oppty_dollar / account.arr
        expansion_bonus = min(10, expansion_ratio * 20)
        commercial_bonus += expansion_bonus
        if expansion_bonus >= 5:
            factors.append(HealthFactor("Strong expansion opportunity", expansion_bonus))

    if account.renewal_date:
        days_to_renewal = (account.renewal_date - date.today()).days
        if 0 <= days_to_renewal <= 60 and adoption_ratio < 0.5:
            commercial_bonus -= 5
            factors.append(HealthFactor("Renewal risk: low adoption", -5))

    final_score = max(0, min(110, base_score + commercial_bonus))
    if final_score >= 75:
        risk_label = "Green"
    elif final_score >= 50:
        risk_label = "Amber"
    else:
        risk_label = "Red"

    factors.sort(key=lambda factor: abs(factor.impact), reverse=True)
    return final_score, factors[:10], risk_label


def save_health_snapshot(
    session, account: models.Account, *, commit: bool = True
) -> models.HealthSnapshot:
    """
    Calculate and save a health snapshot for an account.
    """
    score, factors, risk_label = calculate_health_score(account)
    account.health_score = score
    account.health_bucket = models.HealthBucketEnum[risk_label.upper()]

    snapshot = models.HealthSnapshot(
        account_id=account.id,
        calculated_at=datetime.utcnow(),
        score=score,
        risk_label=models.HealthBucketEnum[risk_label.upper()],
        top_factors=json.dumps([factor.to_dict() for factor in factors]),
    )

    session.add(snapshot)
    session.add(account)
    if commit:
        session.commit()
        session.refresh(snapshot)
    else:
        session.flush()
    
    return snapshot


def recompute_all_health_scores(session) -> int:
    """Recompute health scores for all accounts."""
    from sqlmodel import select

    accounts = session.exec(select(models.Account)).all()
    count = 0
    for account in accounts:
        save_health_snapshot(session, account)
        count += 1
    return count
