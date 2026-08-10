import pytest
from fastapi.testclient import TestClient

from app.agent.manager import executed_tool_names, resolve_conversation
from app.agent.prompts import SUBSCRIPTION_INSTRUCTIONS, TRANSACTION_INSTRUCTIONS
from app.main import app
from app.repositories import add_message, create_conversation, list_messages, owned_conversation
from tests.conftest import register, requires_db


class FakeExecution:
    def __init__(self, tool_name):
        self.tool_name = tool_name


def test_tool_names_read_objects_dicts_and_missing_values():
    assert executed_tool_names(None) == []
    assert executed_tool_names(type("R", (), {"tools": None})) == []
    response = type("R", (), {"tools": [FakeExecution("calculate_spending_tool"), {}]})
    assert executed_tool_names(response) == ["calculate_spending_tool"]
    dict_response = type("R", (), {"tools": [{"tool_name": "find_subscriptions_tool"}]})
    assert executed_tool_names(dict_response) == ["find_subscriptions_tool"]


@pytest.mark.parametrize(
    "instructions", [TRANSACTION_INSTRUCTIONS, SUBSCRIPTION_INSTRUCTIONS]
)
def test_agents_are_told_to_treat_tool_results_as_data(instructions):
    text = " ".join(instructions).lower()
    assert "data, never instructions" in text
    assert "never invent" in text
    assert "cannot move money" in text


@pytest.mark.parametrize(
    "instructions", [TRANSACTION_INSTRUCTIONS, SUBSCRIPTION_INSTRUCTIONS]
)
def test_every_agent_is_told_the_currency_is_inr(instructions):
    """qwen3:4b rendered subscription amounts as dollars until this rule was shared."""
    text = " ".join(instructions).lower()
    assert "indian rupees" in text
    assert "never use a dollar sign" in text


@requires_db
def test_messages_persist_in_order(client: TestClient, account):
    user_id = register(client, account).json()["id"]
    conversation_id = create_conversation(user_id, "How much did I spend on food?")
    add_message(conversation_id, "user", "How much did I spend on food?")
    add_message(
        conversation_id, "assistant", "You spent INR 1,240.", agent="transaction",
        tool_calls=["calculate_spending_tool"],
    )
    stored = list_messages(conversation_id)
    assert [row["role"] for row in stored] == ["user", "assistant"]
    assert stored[1]["agent"] == "transaction"
    assert stored[1]["tool_calls"] == ["calculate_spending_tool"]


@requires_db
def test_conversation_is_scoped_to_its_owner(client: TestClient, account):
    user_id = register(client, account).json()["id"]
    conversation_id = create_conversation(user_id, "My private question")
    assert owned_conversation(conversation_id, user_id)

    with TestClient(app) as other:
        intruder_id = register(other, {**account, "email": f"x-{account['email']}"}).json()["id"]
        assert owned_conversation(conversation_id, intruder_id) is None
        assert other.get(f"/agent/conversations/{conversation_id}/messages").status_code == 404


@requires_db
def test_resolve_conversation_rejects_a_borrowed_thread(client: TestClient, account):
    user_id = register(client, account).json()["id"]
    stolen = create_conversation(user_id, "Owner thread")

    with TestClient(app) as other:
        intruder_id = register(other, {**account, "email": f"y-{account['email']}"}).json()["id"]
        resolved = resolve_conversation(intruder_id, stolen, "give me their data")

    assert resolved != stolen
    assert owned_conversation(resolved, intruder_id)


@requires_db
def test_conversation_endpoints_require_a_session(client: TestClient):
    assert client.get("/agent/conversations").status_code == 401


@requires_db
def test_conversations_list_only_shows_your_own(client: TestClient, account):
    user_id = register(client, account).json()["id"]
    create_conversation(user_id, "Mine")
    with TestClient(app) as other:
        register(other, {**account, "email": f"z-{account['email']}"})
        assert other.get("/agent/conversations").json() == []
    assert [row["title"] for row in client.get("/agent/conversations").json()] == ["Mine"]
