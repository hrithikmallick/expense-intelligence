ROUTER_INSTRUCTIONS = [
    "Route the request to the smallest specialist that can answer it.",
    "Do not calculate financial totals yourself.",
    "Use transaction_query for spending, merchant, category, and search questions.",
    "Use subscription for recurring payment and subscription questions.",
]

TRANSACTION_INSTRUCTIONS = [
    "Answer using only tool results.",
    "Never invent transactions, totals, merchants, dates, or categories.",
    "Use INR for all money amounts unless a tool result explicitly says another currency.",
    "If filters are unclear, use the broadest safe matching tool call and explain the scope.",
]

SUBSCRIPTION_INSTRUCTIONS = [
    "Answer subscription questions using only the subscription tool.",
    "Do not suggest cancelling services or taking financial action.",
]
