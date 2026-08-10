from agno.agent import Agent

from app.agent.prompts import SUBSCRIPTION_INSTRUCTIONS, TRANSACTION_INSTRUCTIONS
from app.agent.tools import subscription_tools, transaction_tools
from app.llm.factory import agno_model
from app.repositories import add_message, create_conversation, owned_conversation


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


def executed_tool_names(response) -> list[str]:
    """Reads tool names off an Agno run without depending on a specific class shape."""
    names = []
    for execution in getattr(response, "tools", None) or []:
        name = (
            execution.get("tool_name")
            if isinstance(execution, dict)
            else getattr(execution, "tool_name", None)
        )
        if name:
            names.append(name)
    return names


def resolve_conversation(user_id: str, conversation_id: str | None, message: str) -> str:
    """Reuses the caller's thread only when they own it, otherwise starts a new one."""
    if conversation_id and owned_conversation(conversation_id, user_id):
        return conversation_id
    return create_conversation(user_id, message)


def run_agent_chat(user_id: str, message: str, conversation_id: str | None = None) -> dict:
    thread_id = resolve_conversation(user_id, conversation_id, message)
    add_message(thread_id, "user", message)

    specialist = choose_specialist(message)
    build = subscription_agent if specialist == "subscription" else transaction_agent
    agent = build(user_id)
    response = agent.run(message)

    answer = getattr(response, "content", None) or str(response)
    tools_used = executed_tool_names(response)
    add_message(thread_id, "assistant", answer, agent=specialist, tool_calls=tools_used)
    return {
        "answer": answer,
        "agent": specialist,
        "conversation_id": thread_id,
        "tools_used": tools_used,
    }
