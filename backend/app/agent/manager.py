from agno.agent import Agent

from app.agent.prompts import (
    ROUTER_INSTRUCTIONS,
    SUBSCRIPTION_INSTRUCTIONS,
    TRANSACTION_INSTRUCTIONS,
)
from app.agent.tools import subscription_tools, transaction_tools
from app.llm.factory import agno_model


def route_agent() -> Agent:
    return Agent(
        name="Router Agent",
        id="router",
        model=agno_model("router"),
        instructions=ROUTER_INSTRUCTIONS,
        markdown=False,
    )


def transaction_agent(user_id: str) -> Agent:
    return Agent(
        name="Transaction Query Agent",
        id="transaction_query",
        model=agno_model("transaction"),
        tools=transaction_tools(user_id),
        instructions=TRANSACTION_INSTRUCTIONS,
        markdown=False,
    )


def subscription_agent(user_id: str) -> Agent:
    return Agent(
        name="Subscription Agent",
        id="subscription",
        model=agno_model("subscription"),
        tools=subscription_tools(user_id),
        instructions=SUBSCRIPTION_INSTRUCTIONS,
        markdown=False,
    )


def choose_specialist(message: str) -> str:
    """Keeps routing deterministic until Agno team handoffs are worth adding."""
    text = message.lower()
    if "subscription" in text or "recurring" in text:
        return "subscription"
    return "transaction"


def run_agent_chat(user_id: str, message: str) -> dict:
    specialist = choose_specialist(message)
    agent = (
        subscription_agent(user_id)
        if specialist == "subscription"
        else transaction_agent(user_id)
    )
    response = agent.run(message)
    return {
        "answer": getattr(response, "content", str(response)),
        "agent": specialist,
        "tool_used": "agno_tool_call",
        "transactions": [],
    }
