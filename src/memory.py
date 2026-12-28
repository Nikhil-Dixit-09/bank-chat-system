"""Remember the knowledge base chunks retrieved earlier in each chat.

Why: the model only sees what is in the prompt. Its earlier answers are in the chat history as
plain text, but the chunks they were based on were not, so a follow-up question made the model
look as if it was quoting facts it had never been given. Here every chat keeps the chunks it has
already retrieved and sends them again with the next question.

How it stays small:
- chunks are stored once (de-duplicated by chunk id), not once per question;
- the newest chunks win, and a chunk that is retrieved again moves back to the front;
- the prompt gets at most MAX_CONTEXT_CHUNKS chunks, and the store keeps at most MAX_STORED_CHUNKS;
- a new conversation (empty history) starts with an empty store, and only the most recent
  MAX_SESSIONS chats are kept in memory.

Tool results are remembered the same way, so a tool is called at most once per chat. They hold
customer data, so they are stored per logged-in user AND chat: the session id is sent by the
browser, and on its own must never be enough to reach another customer's data.

Both are cleared when the chat's page goes away (log out, tab closed or refreshed).
"""

from collections import OrderedDict

MAX_CONTEXT_CHUNKS = 20   # chunks put in one prompt: this question's chunks first, then earlier ones
MAX_STORED_CHUNKS = 40    # chunks remembered per chat
MAX_SESSIONS = 200        # chats remembered at once

# session id -> OrderedDict(chunk id -> Document), oldest first
_sessions: "OrderedDict[str, OrderedDict]" = OrderedDict()

# (username, session id) -> {tool name: the tool's result}, oldest first
_tool_results: "OrderedDict[tuple, dict]" = OrderedDict()


def recall_tool_results(username, session_id, new_conversation=False) -> dict:
    """Return the tool results saved for this user's chat, as {tool name: result}.

    The returned dict is the saved one, so adding a result to it remembers that result.
    """
    key = (username, session_id)
    results = _tool_results.pop(key, None)
    if results is None or new_conversation:
        results = {}
    _tool_results[key] = results
    while len(_tool_results) > MAX_SESSIONS:
        _tool_results.popitem(last=False)
    return results


def forget_chat(username, session_id):
    """Drop everything remembered for one chat: its chunks and its saved tool results."""
    _sessions.pop(session_id, None)
    _tool_results.pop((username, session_id), None)


def _chunk_key(doc) -> str:
    return doc.metadata.get("chunk_id") or doc.page_content


def remember_chunks(session_id, chunks, new_conversation=False):
    """Store this question's chunks and return the chunks to put in the prompt.

    `chunks` is the retriever output: a list of (document, score).
    Returns a list of (document, score): the chunks retrieved for this question come first with
    their real score, followed by chunks remembered from earlier questions with score None.
    """
    store = _sessions.pop(session_id, None)        # pop and re-add so recently used chats stay in memory
    if store is None or new_conversation:
        store = OrderedDict()
    _sessions[session_id] = store
    while len(_sessions) > MAX_SESSIONS:
        _sessions.popitem(last=False)

    current, current_keys = [], set()
    for doc, score in chunks:
        key = _chunk_key(doc)
        if key in current_keys:
            continue
        current_keys.add(key)
        current.append((doc, score))
        store[key] = doc
        store.move_to_end(key)                     # newest at the end
    while len(store) > MAX_STORED_CHUNKS:
        store.popitem(last=False)

    room = max(0, MAX_CONTEXT_CHUNKS - len(current))
    earlier = [(doc, None) for key, doc in reversed(store.items()) if key not in current_keys][:room]
    return current + earlier
