# Bank Chat System: Architecture

A customer-support chatbot for a bank, behind a login. It answers policy questions from a markdown **knowledge base** (RAG), answers questions about the logged-in customer's own data from a **SQLite** database through two tools, and streams the answer from **Claude**.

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
        AUTH["auth.py<br/>login whitelist"]
        UI["main.py<br/>Gradio chat UI"]
        RET["retriever.py<br/>top-K chunk search"]
        MEM["memory.py<br/>chunks and tool results per chat"]
        MOD["model.py<br/>prompt, tool loop, streaming"]
        TOOLS["tools.py<br/>getCustomerData<br/>cardVariantsTool"]
        SQL["customer_data.py<br/>card_variants.py<br/>read-only SQL"]
        AUTH --> UI
        UI --> RET
        UI --> MEM
        UI --> MOD
        MOD --> TOOLS --> SQL
    end

    CLAUDE{{"Claude API<br/>claude-sonnet-5-5"}}
    USER(("Customer"))

    USER <--> UI
    CH -. "similarity search" .-> RET
    DB -. "read only" .-> SQL
    MOD <--> CLAUDE
```

---

## 2. What happens for one chat message

```mermaid
sequenceDiagram
    autonumber
    actor C as Customer
    participant UI as main.py
    participant R as retriever.py + Chroma
    participant M as memory.py
    participant P as model.py
    participant L as Claude API
    participant T as tools.py
    participant DB as SQLite

    C->>UI: types a question (already logged in)
    UI->>R: get_top_chunks(message)
    R-->>UI: 5 closest chunks with distances
    UI->>M: remember_chunks() and recall_tool_results()
    M-->>UI: chunks for the prompt + saved tool results
    UI->>P: call_to_model(message, chunks, history, username, tool_results)
    P->>L: prompt + history + tools not used yet (streaming)
    opt Claude asks for a tool
        L-->>P: tool call, with no arguments
        P->>T: run_tool(name, username)
        T->>DB: parameterised read-only query
        DB-->>T: rows
        T-->>P: JSON
        Note over P: The result is saved for the rest of the chat
        P->>L: the same messages + tool call + result
    end
    loop as the answer is written
        L-->>P: text piece
        P-->>UI: reply so far (yield)
        UI-->>C: answer grows on screen
    end
```

One reply can take several rounds of tool calls. `MAX_TOOL_ROUNDS` in `model.py` stops it at 5 API calls.

---

## 3. What the model receives

```mermaid
flowchart TB
    subgraph REQUEST["One request to Claude"]
        direction TB
        SYS["SYSTEM message<br/>1. rules: use only the context and tool results,<br/>include page links, never ask for PIN / CVV / OTP<br/>2. context block with the chunks<br/>3. tools already used in this chat, with their results"]
        HIST["HISTORY: earlier user and assistant messages"]
        NEW["NEW user message"]
        DEFS["TOOL DEFINITIONS<br/>only the tools not used yet"]
        SYS --> HIST --> NEW --> DEFS
    end

    subgraph CONTEXT["Context block, one numbered document per chunk"]
        direction TB
        D1["document 1: retrieved_for = latest question<br/>chunk text + Page link"]
        D2["document 2: retrieved_for = latest question"]
        D3["document 3: retrieved_for = earlier in this conversation"]
    end

    SYS --- CONTEXT
```

Only the chunk text and its page link are sent from each chunk. Chunk ids, scores and other metadata stay out of the prompt.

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

## 5. Memory: chunks and tool results

The model only sees what is in the prompt, so facts used in an earlier answer must be sent again. `memory.py` keeps two stores in server memory.

### Chunks (why follow-up questions work)

```mermaid
flowchart TB
    Q["New question"] --> S["Search Chroma: top 5 chunks"]
    S --> ST{"Chunk store<br/>keyed by Gradio session id"}
    ST --> M1["Add chunks, de-duplicated by chunk_id.<br/>A chunk found again moves to the newest position."]
    M1 --> M2["Prompt = this question's chunks first<br/>then remembered chunks, newest first<br/>up to 20 in total"]
    M2 --> OUT["Sent to the model"]

    LIM["Limits: 40 chunks per chat, 200 chats in memory"] -. "oldest dropped" .-> ST
```

### Tool results (why a tool runs once per chat)

```mermaid
flowchart TB
    Q["New question"] --> ST{"Tool result store<br/>keyed by username AND session id"}
    ST -- "tool already used" --> A["Result is added to the system prompt.<br/>The tool is not offered again."]
    ST -- "tool not used yet" --> B["Tool is offered to Claude.<br/>If called, it runs and the result is saved."]
```

The key includes the username because the session id is sent by the browser, and on its own must never reach another customer's data.

### When memory is cleared

| Event | What happens |
|---|---|
| New conversation (empty history) | Both stores start empty for that chat |
| Log out, tab closed or page refreshed | `demo.unload` calls `forget_chat()`, which drops both |
| More than 200 chats | The least recently used one is dropped |
| App restart | Everything is gone |

---

## 6. Login and log out

```mermaid
flowchart LR
    V(("Visitor")) --> L["Gradio login page"]
    L --> C{"auth.py<br/>check_login"}
    C -- "not in the whitelist" --> L
    C -- "match" --> CHAT["Chat<br/>request.username = customer id"]
    CHAT -- "Log out button" --> O["/logout?all_session=false"]
    O --> L
```

- The whitelist is five logins from `.env`: `ACC1` to `ACC4` and `guest`. The app does not start if one is missing.
- The username is the `customer_id` in the database. `guest` has no customer record.
- `all_session=false` signs out only the browser that clicked, not everyone sharing that username.

---

## 7. SQLite customer data

Built by `notebooks/03_sqlite_customer_data.ipynb`. The knowledge base answers *"what are the rules?"*, this answers *"what are my numbers?"*.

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

Every table except `card_variants` has a `customer_id`.

### The two tools

```mermaid
flowchart LR
    CL{{"Claude"}} -- "getCustomerData()" --> T["tools.py<br/>run_tool(name, username)"]
    CL -- "cardVariantsTool()" --> T
    LOGIN["logged-in username"] --> T
    T --> CD["customer_data.py<br/>get_customer_details(customer_id)"]
    T --> CV["card_variants.py<br/>get_card_variants()"]
    CD --> DB[("SQLite, read only")]
    CV --> DB
```

| Tool | Returns |
|---|---|
| `getCustomerData` | The logged-in customer's profile, accounts, debit and credit cards, loans, transfer limits, security settings and service requests. `"found": false` for a guest |
| `cardVariantsTool` | Every row of `card_variants`: maximum limits and annual fees |

- Neither tool takes arguments. The customer id comes only from the login, never from the chat or from Claude.
- The SQL is fixed and parameterised, and the database is opened read only.
- The system prompt tells Claude to share only what answers the question.

---

## 8. Retrieval evaluation

`eval/` measures how well the vector search finds what is needed to answer a question. It uses the same `get_top_chunks` and Chroma collection as the app. Claude is not called.

```mermaid
flowchart LR
    Q["questions.jsonl<br/>50 questions, answers<br/>and evidence"] --> R["get_top_chunks()<br/>top 10 chunks"]
    R --> M{"Chunk from the labelled file<br/>with the labelled text?"}
    M --> S["recall@1, 3, 5, 10<br/>and MRR@5"]
```

Each line of `questions.jsonl` holds a customer-style question, its answer, and the facts needed to answer it. A fact is labelled with a source file and a piece of its text, not a chunk id, so the labels still work after re-chunking. A fact found in more than one file lists each of them.

| Metric | Meaning | Score |
|---|---|---|
| recall@1 | Share of the needed facts found in the first chunk | 0.800 |
| recall@3 | Share found in the top 3 | 0.900 |
| recall@5 | Share found in the top 5, which is what the app uses | 0.980 |
| recall@10 | Share found in the top 10 | 0.980 |
| MRR@5 | 1 / rank of the first relevant chunk, 0 if not in the top 5 | 0.866 |

Recall and MRR are averaged over the questions. Run it after changing the knowledge base, chunking or embedding model:

`uv run python eval/retrieval_metrics.py`

---

## 9. Project layout

```
bank-chat-system/
├── README.md                       setup and usage
├── ARCHITECTURE.md                 this file
├── pyproject.toml                  dependencies (uv)
├── .env                            API key and logins (never committed)
├── data/
│   ├── knowledge_base/             20 markdown files in 7 folders (loans, cards_and_limits, ...)
│   ├── chroma/                     vector DB, generated by notebook 02 (gitignored)
│   └── sqlite/                     bank.db, generated by notebook 03 (gitignored)
├── eval/
│   ├── questions.jsonl             50 labelled questions
│   └── retrieval_metrics.py        recall and MRR of the vector search
├── notebooks/
│   ├── 01_call_to_claude.ipynb     first API call
│   ├── 02_ingest_knowledge_base    chunk, embed, store in Chroma
│   └── 03_sqlite_customer_data     schema and sample customers
└── src/
    ├── main.py                     entry point: Gradio UI, chat(), log out
    ├── auth.py                     login whitelist
    ├── model.py                    system prompt, Claude call, tool loop
    ├── tools.py                    tool definitions and run_tool()
    ├── customer_data.py            one customer's records as JSON
    ├── card_variants.py            card variant limits as JSON
    ├── retriever.py                search Chroma for the closest chunks
    └── memory.py                   chunks and tool results remembered per chat
```

Run it: `uv run python src/main.py`

---

## 10. Key design decisions

| Decision | Why |
|---|---|
| Split on markdown headers first | A chunk never mixes two topics, so a section like "Method 2: ATM" stays whole. |
| Breadcrumb added to each chunk | A short chunk still carries its document title and heading, which helps both search and the model. |
| Free local embeddings (bge-base) | No API key or per-call cost. Claude is used only for chat. |
| Chunks remembered per chat | Earlier answers rest on earlier chunks. Resending them stops the model from looking as if it invented facts. |
| Chunks tagged by origin | The model knows which material is fresh and which came from earlier turns. |
| Streaming reply | The answer appears word by word instead of after a long wait. |
| Tools take no arguments | Nothing typed in the chat can change whose data is read. |
| SQL lookups as fixed functions | The model never writes SQL, and customer queries are filtered by `customer_id`. |
| Tool results saved per chat | The database is read once, and a used tool is not called again. |
| Page links in the knowledge base | Answers can point the customer to the exact page, for example `www.bank.in/cards/international/enable`. |
