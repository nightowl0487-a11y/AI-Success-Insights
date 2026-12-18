from datetime import date, timedelta
from types import SimpleNamespace

from app.health_scoring import calculate_health_score, normalize
from app.playbooks import get_all_playbooks, recommend_playbooks


def make_account(**overrides):
    values = {
        "active_users": 100,
        "seats_purchased": 100,
        "feature_x_adoption": 1.0,
        "weekly_active_pct": 1.0,
        "time_to_value_days": 7,
        "tickets_last_30d": 0,
        "critical_tickets_90d": 0,
        "sla_breaches_90d": 0,
        "nps": 100,
        "qbr_last_date": date.today(),
        "onboarding_phase": False,
        "expansion_oppty_dollar": 500.0,
        "arr": 1000.0,
        "renewal_date": None,
        "daily_metrics": [],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_normalize_clamps_and_inverts_values():
    assert normalize(0, 0, 10) == 0.0
    assert normalize(5, 0, 10) == 0.5
    assert normalize(20, 0, 10) == 1.0
    assert normalize(0, 0, 10, inverse=True) == 1.0
    assert normalize(10, 0, 10, inverse=True) == 0.0
    assert normalize(10, 5, 5) == 0.5


def test_high_health_account_scores_green_and_explains_positive_factors():
    score, factors, label = calculate_health_score(make_account())

    assert 75 <= score <= 110
    assert label == "Green"
    assert len(factors) <= 10
    assert all(hasattr(factor, "impact") for factor in factors)
    assert any(factor.factor == "Strong expansion opportunity" for factor in factors)


def test_low_health_account_scores_red_and_penalizes_risk_signals():
    account = make_account(
        active_users=1,
        seats_purchased=100,
        feature_x_adoption=0.0,
        weekly_active_pct=0.0,
        time_to_value_days=90,
        tickets_last_30d=30,
        critical_tickets_90d=5,
        sla_breaches_90d=3,
        nps=-100,
        qbr_last_date=date.today() - timedelta(days=180),
        onboarding_phase=True,
        renewal_date=date.today() + timedelta(days=30),
        expansion_oppty_dollar=0.0,
    )

    score, factors, label = calculate_health_score(account)

    assert 0 <= score < 50
    assert label == "Red"
    assert any(factor.factor == "Renewal risk: low adoption" for factor in factors)


def test_average_session_score_uses_recent_daily_metrics_not_active_user_proxy():
    low_session = make_account(
        active_users=100,
        daily_metrics=[
            SimpleNamespace(date=date.today() - timedelta(days=2), avg_session_min=5.0),
            SimpleNamespace(date=date.today() - timedelta(days=1), avg_session_min=5.0),
        ],
    )
    high_session = make_account(
        active_users=100,
        daily_metrics=[
            SimpleNamespace(date=date.today() - timedelta(days=2), avg_session_min=40.0),
            SimpleNamespace(date=date.today() - timedelta(days=1), avg_session_min=40.0),
        ],
    )

    low_score, _, _ = calculate_health_score(low_session)
    high_score, _, _ = calculate_health_score(high_session)

    # Session metrics, not active user counts, determine this 10-point component.
    assert round(high_score - low_score, 5) == 10.0


def test_average_session_score_ignores_metrics_older_than_30_days():
    account_without_metrics = make_account(daily_metrics=[])
    account_with_only_stale_metrics = make_account(
        daily_metrics=[
            SimpleNamespace(
                date=date.today() - timedelta(days=31),
                avg_session_min=40.0,
            )
        ]
    )

    score_without_metrics, _, _ = calculate_health_score(account_without_metrics)
    score_with_stale_metrics, _, _ = calculate_health_score(account_with_only_stale_metrics)

    assert score_with_stale_metrics == score_without_metrics


def test_missing_recent_session_metrics_receive_neutral_score():
    account = make_account(daily_metrics=[])

    score, _, _ = calculate_health_score(account)

    # Neutral 5/10 session component keeps the baseline deterministic.
    assert round(score, 2) == 101.67


def test_playbook_catalog_and_risk_matching_are_deterministic():
    playbooks = get_all_playbooks()
    recommendations = recommend_playbooks(["Low user engagement"], top_n=3)

    assert len(playbooks) == 10
    assert len(recommendations) <= 3
    assert recommendations
    assert recommendations == sorted(
        recommendations,
        key=lambda item: item.relevance_score,
        reverse=True,
    )
    assert all(
        "Low user engagement" in item.matching_risk_factors
        for item in recommendations
    )
