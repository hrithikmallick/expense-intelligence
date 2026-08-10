from app.agent.manager import choose_specialist, subscription_agent, transaction_agent


def test_choose_specialist_routes_small_agents():
    assert choose_specialist("Which subscriptions are active?") == "subscription"
    assert choose_specialist("How much did I spend on food?") == "transaction"


def test_transaction_agent_has_safe_tools(monkeypatch):
    monkeypatch.setattr("app.agent.manager.agno_model", lambda _: "openai:gpt-4.1-mini")
    agent = transaction_agent("user-id")
    assert agent.name == "Transaction Query Agent"
    assert len(agent.tools) == 4


def test_subscription_agent_has_only_subscription_tools(monkeypatch):
    monkeypatch.setattr("app.agent.manager.agno_model", lambda _: "openai:gpt-4.1-mini")
    agent = subscription_agent("user-id")
    assert agent.name == "Subscription Agent"
    assert len(agent.tools) == 1
