# bank-chat-system

A customer support chatbot for a bank. It answers policy questions from a markdown knowledge base, and answers questions about the logged-in customer's own accounts, cards and loans from a SQLite database. The answers are written by Claude.

All customers and data in this project are made up.

## Features

- **Knowledge base answers (RAG):** the closest sections of the markdown documents are found for each question and given to Claude, along with the matching page link.
- **Customer data tools:** Claude can look up the logged-in customer's records and the debit card variant limits.
- **Login and log out:** only the usernames and passwords listed in `.env` can open the chat.
- **Chat memory:** earlier knowledge base sections and tool results are reused in the same chat.
- **Streaming replies** in a Gradio web interface.

## How it works

1. You log in. Your username (for example `ACC2`) is your customer id.
2. For each question, the app searches the knowledge base (Chroma) for the closest sections.
3. Claude gets those sections, the chat history and two tools:

   | Tool | Returns |
   |---|---|
   | `getCustomerData` | Everything the database holds about the logged-in customer. A guest gets `"found": false` |
   | `cardVariantsTool` | Limits and annual fees of the Classic, Platinum and Signature debit cards |

4. If Claude asks for a tool, the app runs it and sends the result back. The reply is streamed to the chat.

Neither tool takes any input. The customer id always comes from the login, so nothing typed in the chat can change whose data is read.

## Setup

You need Python 3.12 or newer, [uv](https://docs.astral.sh/uv/) and a [Claude API key](https://platform.claude.com/keys/api-keys).

### 1. Install the dependencies

```bash
uv sync
```

### 2. Create a `.env` file

Create `.env` in the project root. It is ignored by git.

CLAUDE_API_KEY=your-api-key

CUSTOMER_1_USERNAME
CUSTOMER_1_PASSWORD
CUSTOMER_2_USERNAME
CUSTOMER_2_PASSWORD
CUSTOMER_3_USERNAME
CUSTOMER_3_PASSWORD
CUSTOMER_4_USERNAME
CUSTOMER_4_PASSWORD
GUEST_USERNAME
GUEST_PASSWORD
```

All five logins are required, or the app will not start. To generate a password:

```bash
uv run python -c "import secrets; print(secrets.token_urlsafe(16))"
```

### 3. Build the data

The search index and the database are generated locally and are not in git. Open these notebooks (for example in VS Code), select the `.venv` kernel and run all cells:

1. `notebooks/02_ingest_knowledge_base.ipynb` builds the search index in `data/chroma/`. The first run downloads the embedding model (`BAAI/bge-base-en-v1.5`).
2. `notebooks/03_sqlite_customer_data.ipynb` creates `data/sqlite/bank.db` with the sample customers. Running it again deletes the database and rebuilds it.

Run notebook 02 again whenever you change the knowledge base.

### 4. Run the app

```bash
uv run python src/main.py
```

Open the local address printed in the terminal, usually http://127.0.0.1:7860.

> **Note:** `share=True` in `src/main.py` also creates a public link that anyone on the internet can open (they still need a login). Set it to `share=False` to keep the app on your computer.

## Demo logins

| Username | Customer | Worth asking about |
|---|---|---|
| `ACC1` | Aarav Sharma | International usage (off), personal loan |
| `ACC2` | Priya Nair | International usage (on until 31 December 2026), credit card |
| `ACC3` | Rohan Mehta | Signature card limits, home loan, card replacement |
| `ACC4` | Sneha Iyer | Expired KYC, online and contactless payments |
| `guest` | No customer record | General questions only |

The database also holds `ACC5` and `ACC6`, which have no login.

## Project structure

```
src/
├── main.py             Gradio interface and log out
├── auth.py             login check
├── model.py            system prompt, Claude call and tool loop
├── tools.py            getCustomerData and cardVariantsTool
├── customer_data.py    one customer's records as JSON
├── card_variants.py    card variant limits as JSON
├── retriever.py        knowledge base search
└── memory.py           chunks and tool results remembered per chat
notebooks/
├── 01_call_to_claude.ipynb          first API call
├── 02_ingest_knowledge_base.ipynb   builds the search index
└── 03_sqlite_customer_data.ipynb    builds the sample database
data/
├── knowledge_base/     policy documents in markdown
├── chroma/             search index (generated)
└── sqlite/             bank.db (generated)
```

[ARCHITECTURE.md](ARCHITECTURE.md) has diagrams of the design. It was written before the login and the database tools were added.

## Customer data

- When Claude uses `getCustomerData`, the whole record, including mobile number, email and balances, is sent to the Claude API.
- Tool results are kept in memory per user and chat, and cleared on log out, tab close or refresh.

## Before using real data

This is a learning project. At least these need to change first:

- Passwords are stored as plain text in `.env`. Store password hashes instead.
- The app does not limit failed login attempts, and the public link is on by default.
- Messages, chat history and full customer records are printed to the terminal.
- A tool result is not refreshed during a chat, so a balance or card status can be out of date until a new chat starts.
- Claude is not told today's date, so it can misjudge expiry dates and time limits.
