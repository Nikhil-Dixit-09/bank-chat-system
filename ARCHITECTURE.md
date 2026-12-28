# Bank Chat System: Architecture

A customer-support chatbot for a bank. It answers questions from a markdown **knowledge base** (RAG), streams the answer from **Claude**, and has a **SQLite** layer of customer data that is built but not yet connected to the chat.

> The diagrams are [Mermaid](https://mermaid.js.org/). They render on GitHub and in VS Code with a Mermaid preview extension.

---

## 1. The big picture

Two separate flows: an **offline** one that prepares the data (run from notebooks) and an **online** one that runs for every chat message.

```mermaid
flowchart LR
    subgraph OFFLINE["OFFLINE: prepare the data (notebooks)"]
        direction TB
        KB["data/knowledge_base/<br/>20 markdown files<br/>+ page links"]
        NB2["notebooks/02_ingest_knowledge_base"]
        CH[("Chroma vector DB<br/>data/chroma/<br/>collection: bank_knowledge_base")]
        NB3["notebooks/03_sqlite_customer_data"]
        DB[("SQLite<br/>data/sqlite/bank.db<br/>9 tables")]
        KB --> NB2 --> CH
        NB3 --> DB
    end

    subgraph ONLINE["ONLINE: answer a chat message (src/)"]
        direction TB
        UI["Gradio chat UI<br/>src/main.py"]
        RET["retriever.py<br/>top-K chunk search"]
        MEM["memory.py<br/>chunks remembered per chat"]
        MOD["model.py<br/>prompt + streaming call"]
        UI --> RET --> MEM --> MOD --> UI
    end

    CLAUDE{{"Claude API<br/>claude-sonnet-5-5"}}

    CH -. "similarity search" .-> RET
    MOD <--> CLAUDE
    DB -. "NOT connected yet:<br/>planned lookup tools" .-> MOD

    USER(("Customer")) <--> UI
```

---

## 2. What happens for one chat message

```mermaid
sequenceDiagram
    autonumber
    actor C as Customer
    participant UI as Gradio UI (main.py)
    participant R as retriever.py
    participant V as Chroma + bge-base embeddings
    participant M as memory.py
    participant P as model.py
    participant L as Claude API

    C->>UI: types a question
    UI->>R: get_top_chunks(message)
    R->>V: embed the question, find the 5 closest chunks
    V-->>R: chunks + distance scores
    R-->>UI: [(chunk, score), ...]
    UI->>M: remember_chunks(session, chunks, new_conversation)
    Note over M: This question's chunks come first.<br/>Chunks from earlier questions in this chat follow with score = None.<br/>Capped at 20 chunks in the prompt.
    M-->>UI: chunks for the prompt
    UI->>P: call_to_model(message, chunks, history)
    Note over P: System prompt + chunks tagged<br/>"latest question" / "earlier in this conversation"<br/>+ chat history + new message
    P->>L: chat.completions.create(stream=True)
    loop every few words
        L-->>P: text piece
        P-->>UI: reply so far (yield)
        UI-->>C: answer grows on screen
    end
```

---

## 3. What the model receives

```mermaid
flowchart TB
    subgraph PROMPT["Messages sent to Claude"]
        direction TB
        SYS["SYSTEM message<br/>rules: answer only from context, include page links,<br/>never ask for PIN / CVV / OTP, cannot see account data"]
        CTX["inside the system message: the context block"]
        HIST["HISTORY: earlier user and assistant messages"]
        NEW["NEW user message"]
        SYS --- CTX
        SYS --> HIST --> NEW
    end

    subgraph CONTEXT["Context block, one numbered document per chunk"]
        direction TB
        D1["document 1: retrieved_for = latest question<br/>chunk text + Page link"]
        D2["document 2: retrieved_for = latest question"]
        D3["document 3: retrieved_for = earlier in this conversation"]
    end

    CTX --- CONTEXT
```

Only the chunk text and its page link are sent. Chunk ids, scores and other metadata stay out of the prompt.

---

## 4. Offline pipeline: knowledge base to Chroma

Run `notebooks/02_ingest_knowledge_base.ipynb` step by step. All tunable values are in its Step 1.

```mermaid
flowchart LR
    A["markdown files<br/>front matter: title, category, url"] --> B["Step 2<br/>load files,<br/>front matter becomes metadata"]
    B --> C["Step 3<br/>MarkdownHeaderTextSplitter<br/>split on #, ##, ###"]
    C --> D["Step 4 optional<br/>RecursiveCharacterTextSplitter<br/>size cap + overlap"]
    D --> E["Step 5<br/>add breadcrumb<br/>Title > Heading > Subheading<br/>+ chunk_id"]
    E --> F["Step 7<br/>inspect the exact chunks"]
    F --> G["Step 8<br/>embed with<br/>BAAI/bge-base-en-v1.5<br/>768 dims, free, local"]
    G --> H[("Step 9<br/>Chroma<br/>cosine distance")]
```

Each stored chunk carries this metadata: `source`, `category`, `title`, `page_url`, `section`, `chunk_index`, `chunk_id`.

The settings in `src/retriever.py` (collection name, embedding model) **must match** the ingestion notebook, or searches return garbage.

---

## 5. Chunk memory (why follow-up questions work)

The model only sees what is in the prompt, so facts used in an earlier answer must be sent again.

```mermaid
flowchart TB
    Q["New question"] --> S["Search Chroma: top 5 chunks"]
    S --> ST{"Session store<br/>keyed by Gradio session id"}
    ST --> M1["Add chunks, de-duplicated by chunk_id.<br/>A chunk found again moves to the newest position."]
    M1 --> M2["Prompt = this question's chunks first<br/>then remembered chunks, newest first<br/>up to 20 in total"]
    M2 --> OUT["Sent to the model"]

    N["Empty history = new conversation"] -. "clears the store" .-> ST
    LIM["Limits: 40 chunks per chat, 200 chats in memory"] -. "oldest dropped" .-> ST
```

The store lives in server memory, so restarting the app clears it.

---

## 6. SQLite customer data (built, not yet connected to the chat)

Built and tested in `notebooks/03_sqlite_customer_data.ipynb`. The knowledge base answers *"what are the rules?"*, this answers *"what are my numbers?"*.

```mermaid
erDiagram
    CUSTOMERS ||--o{ ACCOUNTS : owns
    CUSTOMERS ||--o{ DEBIT_CARDS : holds
    CUSTOMERS ||--o{ CREDIT_CARDS : holds
    CUSTOMERS ||--o{ LOANS : borrows
    CUSTOMERS ||--|| TRANSFER_SETTINGS : has
    CUSTOMERS ||--|| SECURITY_SETTINGS : has
    CUSTOMERS ||--o{ SERVICE_REQUESTS : raises
    ACCOUNTS ||--o{ DEBIT_CARDS : "linked to"
    ACCOUNTS ||--o{ LOANS : "repays from"
    CARD_VARIANTS ||--o{ DEBIT_CARDS : "sets maximums for"

    CUSTOMERS {
        text customer_id PK
        text full_name
        text mobile_number
        text kyc_status
    }
    CARD_VARIANTS {
        text variant PK
        int max_atm_limit
        int max_pos_online_limit
        int max_international_limit
    }
    DEBIT_CARDS {
        int card_id PK
        text variant FK
        text status
        int atm_limit_daily
        int pos_online_limit_daily
        int international_enabled
        text international_valid_until
    }
    CREDIT_CARDS {
        int card_id PK
        int credit_limit
        int available_limit
        int international_enabled
    }
    LOANS {
        int loan_id PK
        text loan_type
        int emi_amount
        int emi_day_of_month
        int overdue_amount
    }
    ACCOUNTS {
        int account_id PK
        text account_type
        real balance
    }
    TRANSFER_SETTINGS {
        int upi_daily_limit
        int imps_daily_limit
        int neft_daily_limit
        int rtgs_daily_limit
    }
    SECURITY_SETTINGS {
        text two_factor_method
        text last_mobile_change
    }
    SERVICE_REQUESTS {
        int request_id PK
        text request_type
        text status
    }
```

The notebook already has read-only lookup functions (`get_debit_card_limits`, `get_international_usage`, `get_loan_summary`, and others). They always take a `customer_id` and use fixed, parameterised SQL, so the model never writes SQL.

**Planned wiring**

```mermaid
flowchart LR
    Q["Customer question"] --> AG["model.py"]
    AG -- "tool call: get_debit_card_limits(customer_id)" --> T["SQL lookup functions"]
    T --> DB[("SQLite")]
    DB --> T --> AG
    AG -- "policy text" --> RAG["Chroma chunks"]
    AG --> ANS["Answer = customer's numbers + bank rules + page link"]
```

---

## 7. Project layout

```
bank-chat-system/
├── ARCHITECTURE.md                 this file
├── pyproject.toml                  dependencies (uv)
├── .env                            CLAUDE_API_KEY, ANTHROPIC_WORKSPACE_ID (never committed)
├── data/
│   ├── knowledge_base/             20 markdown files in 7 folders (loans, cards_and_limits, ...)
│   ├── chroma/                     vector DB, generated by notebook 02 (gitignored)
│   └── sqlite/                     bank.db, generated by notebook 03 (gitignored)
├── notebooks/
│   ├── 01_call_to_claude.ipynb     first API call
│   ├── 02_ingest_knowledge_base    chunk, embed, store in Chroma
│   └── 03_sqlite_customer_data     schema, sample customers, lookup functions
└── src/
    ├── main.py                     entry point: Gradio UI and chat()
    ├── retriever.py                search Chroma for the closest chunks
    ├── memory.py                   remember chunks per chat
    └── model.py                    system prompt, context formatting, streaming Claude call
```

Run it: `uv run python src/main.py`

---

## 8. Key design decisions

| Decision | Why |
|---|---|
| Split on markdown headers first | A chunk never mixes two topics, so a section like "Method 2: ATM" stays whole. |
| Breadcrumb added to each chunk | A short chunk still carries its document title and heading, which helps both search and the model. |
| Free local embeddings (bge-base) | No API key or per-call cost. Claude is used only for chat. |
| Chunks remembered per chat | Earlier answers rest on earlier chunks. Resending them stops the model from looking as if it invented facts. |
| Chunks tagged by origin | The model knows which material is fresh and which came from earlier turns. |
| Streaming reply | The answer appears word by word instead of after a long wait. |
| SQL lookups as fixed functions | The model never writes SQL, and every query is filtered by `customer_id`. |
| Page links in the knowledge base | Answers can point the customer to the exact page, for example `www.bank.in/cards/international/enable`. |

---

## 9. Status

| Part | Status |
|---|---|
| Claude API call | Done |
| Knowledge base (20 files) | Done |
| Chunking and Chroma ingestion | Done (notebook 02) |
| Retrieval, prompt, chunk memory, streaming | Done |
| Gradio chat UI | Done |
| SQLite schema, sample data, lookup functions | Done (notebook 03), **not connected to the chat** |
| Tool calling so the model can use the SQL lookups | Next |
| Customer login or identification | Next (the chat does not yet know which customer is asking) |
| Query rewriting for follow-ups | Tried and removed for now |
