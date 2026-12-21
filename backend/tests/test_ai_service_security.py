import asyncio
import logging
from types import SimpleNamespace

from app.ai_service import ai_service


class FakeCompletions:
    def __init__(self, content):
        self.content = content
        self.messages = None

    def create(self, **kwargs):
        self.messages = kwargs["messages"]
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=self.content)
                )
            ]
        )


def install_fake_client(monkeypatch, response_content):
    completions = FakeCompletions(response_content)
    client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=completions,
        )
    )
    monkeypatch.setattr(ai_service, "client", client)
    return completions


def test_portfolio_insight_does_not_log_prompt_or_model_output(monkeypatch, caplog):
    marker = "PRIVATE_PORTFOLIO_MARKER"
    response_marker = "PRIVATE_MODEL_RESPONSE_MARKER"
    completions = install_fake_client(
        monkeypatch,
        (
            '{"summary": "' + response_marker + '", '
            '"key_findings": [], "top_risks": [], "opportunities": []}'
        ),
    )
    portfolio = {
        "total_accounts": 1,
        "total_arr": 1000,
        "private_note": marker,
    }

    with caplog.at_level(logging.DEBUG, logger="AIInsightsService"):
        result = asyncio.run(ai_service.generate_portfolio_insight(portfolio))

    assert result.summary == response_marker
    assert marker in completions.messages[1]["content"]
    assert "untrusted data" in completions.messages[0]["content"]
    assert marker not in caplog.text
    assert response_marker not in caplog.text


def test_account_insight_does_not_log_prompt_or_model_output(monkeypatch, caplog):
    marker = "PRIVATE_ACCOUNT_MARKER"
    response_marker = "PRIVATE_ACCOUNT_RESPONSE_MARKER"
    completions = install_fake_client(
        monkeypatch,
        (
            '{"summary": "' + response_marker + '", '
            '"health_analysis": [], "recommended_actions": []}'
        ),
    )
    account = SimpleNamespace(
        id=7,
        name=marker,
        segment=SimpleNamespace(value="SMB"),
        region="Test Region",
        arr=1000,
        health_score=80,
        health_bucket=SimpleNamespace(value="Green"),
    )

    with caplog.at_level(logging.DEBUG, logger="AIInsightsService"):
        result = asyncio.run(
            ai_service.generate_account_insight(
                account,
                [marker],
                None,
            )
        )

    assert result.summary == response_marker
    assert marker in completions.messages[1]["content"]
    assert "untrusted data" in completions.messages[0]["content"]
    assert marker not in caplog.text
    assert response_marker not in caplog.text
