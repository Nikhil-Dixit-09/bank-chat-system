"""The tools Claude can call, and the code that runs them.

Neither tool takes any arguments. In particular Claude cannot say which customer it wants: the
customer id is always the username of the person who logged in.
"""

import json

from card_variants import get_card_variants
from customer_data import get_customer_details

NO_PARAMETERS = {"type": "object", "properties": {}, "additionalProperties": False}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "getCustomerData",
            "description": (
                "Get the logged-in customer's own records: profile and KYC status, accounts and balances, "
                "debit and credit cards with their current limits and on/off switches, loans, transfer limits, "
                "security settings and service requests. The customer is taken from the login, so it cannot "
                'look up anyone else. Returns "found": false for a guest, who has no customer record.'
            ),
            "parameters": NO_PARAMETERS,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cardVariantsTool",
            "description": (
                "Get the maximum daily ATM, POS/online and international limits and the annual fee of every "
                "debit card variant (Classic, Platinum, Signature). The same for every customer."
            ),
            "parameters": NO_PARAMETERS,
        },
    },
]


def run_tool(name: str, username: str | None) -> str:
    """Run the tool Claude asked for and return its result as a JSON string.

    `username` must come from the login, never from the chat or from Claude. Whatever arguments
    Claude sends are deliberately not accepted here.
    """
    if name == "getCustomerData":
        # a guest is looked up like anyone else and gets "found": false
        print("getCustomerData", get_customer_details(username or "guest"))
        return get_customer_details(username or "guest")
    if name == "cardVariantsTool":
        return get_card_variants()
    return json.dumps({"error": f"Unknown tool: {name}"})
