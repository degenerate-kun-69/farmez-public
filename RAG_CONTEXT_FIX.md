# RAG Context Fix: Why the Model Was Giving Generic Answers

## Root Cause Summary

The model was ignoring tool outputs and returning generic responses because of **five separate bugs**
spanning `main.py` and `app.py`. Together they prevented the LangGraph ReAct agent from ever being
constructed correctly, stripped all conversation history on each invocation, and silently swallowed
the agent's real response.

---

## Bug 1 — Wrong Import: `create_agent` Does Not Exist

**File:** `main.py` line 31

### What Was Wrong

```python
# BEFORE (broken)
from langchain.agents import create_agent
```

`create_agent` is **not** a function exported by `langchain.agents`. Importing it would raise
`ImportError`, which means the agent was never created at all. The correct function lives in the
`langgraph.prebuilt` package.

### Fix

```python
# AFTER
from langgraph.prebuilt import create_react_agent
```

---

## Bug 2 — Wrong Keyword Argument: `system_prompt=` vs `prompt=`

**File:** `main.py` – `create_agricultural_agent()` function

### What Was Wrong

```python
# BEFORE (broken)
agent = create_agent(
    model=llm,
    tools=agent_tools,
    system_prompt=system_prompt,   # ← invalid kwarg for create_react_agent
)
```

`create_react_agent` (LangGraph ≥ 0.2 / 1.x) accepts `prompt=`, not `system_prompt=`. Passing an
unknown keyword argument silently falls through in some versions and produces an agent that ignores
the system instructions entirely, causing the model to reply without any domain context.

### Fix

```python
# AFTER
agent = create_react_agent(
    model=llm,
    tools=agent_tools,
    prompt=system_prompt,          # ← correct parameter name
)
```

---

## Bug 3 — Chat History Not Passed to Agent in `process_query` (CLI / `main.py`)

**File:** `main.py` – `AgentInterface.process_query()`

### What Was Wrong

```python
# BEFORE (broken) – only the current message, history is discarded
response = self.agent.invoke(
    {"messages": [{"role": "user", "content": user_input}]}
)
```

`self.chat_history` was accumulated after each turn but **never included** in the `invoke` call.
Every query therefore arrived at the LLM without any prior context, so follow-up questions (e.g.
"what did you just recommend?") yielded generic, unrelated answers.

### Fix

```python
# AFTER – full history prepended so the model has context
response = self.agent.invoke(
    {"messages": self.chat_history + [HumanMessage(content=user_input)]}
)
```

---

## Bug 4 — Conversation History Not Passed in `/api/chat` Endpoint (Flask / `app.py`)

**File:** `app.py` – `chat()` route

### What Was Wrong

```python
# BEFORE (broken) – per-session history maintained in memory but never used
response = agent.invoke({
    "messages": [HumanMessage(content=user_message)]   # ← only the new message
})
```

`conversation_history[session_id]` was written to after each request but **never read back** when
building the messages list. This means the agent had no knowledge of any previous turn in the
conversation, making multi-turn RAG impossible.

### Fix

```python
# AFTER – rebuild the full message thread for this session
history_messages = []
for exchange in conversation_history[session_id]:
    history_messages.append(HumanMessage(content=exchange['user']))
    history_messages.append(AIMessage(content=exchange['agent']))
history_messages.append(HumanMessage(content=user_message))

response = agent.invoke({"messages": history_messages})
```

---

## Bug 5 — Incorrect Response Parsing: `hasattr` Instead of `isinstance` Dict Check

**File:** `app.py` – `chat()` route

### What Was Wrong

```python
# BEFORE (broken)
if hasattr(response, 'messages') and len(response.messages) > 0:
    agent_response = response.messages[-1].content
else:
    agent_response = str(response)         # ← always falls here for LangGraph
```

LangGraph's `agent.invoke()` returns a plain Python **dict** (`{"messages": [...]}`). A `dict` has
no `.messages` attribute, so `hasattr(response, 'messages')` is always `False`. The `else` branch
ran every time, producing a raw `str(dict)` dump instead of the actual answer.

### Fix

```python
# AFTER – correct dict check
if isinstance(response, dict) and 'messages' in response and len(response['messages']) > 0:
    last_msg = response['messages'][-1]
    agent_response = last_msg.content if hasattr(last_msg, 'content') else str(last_msg)
else:
    agent_response = str(response)
```

---

## Summary Table

| # | File | Location | Issue | Impact |
|---|------|----------|-------|--------|
| 1 | `main.py` | import | `create_agent` from wrong package | Agent never created → `ImportError` |
| 2 | `main.py` | `create_agricultural_agent` | `system_prompt=` → should be `prompt=` | System instructions silently ignored |
| 3 | `main.py` | `process_query` | Chat history not passed to `invoke` | No conversational context in CLI mode |
| 4 | `app.py` | `/api/chat` endpoint | Session history not passed to `invoke` | No RAG context in web API mode |
| 5 | `app.py` | `/api/chat` endpoint | `hasattr(response, 'messages')` wrong for dicts | Raw dict string returned instead of answer |

Fixing all five bugs together restores correct ReAct tool-calling behaviour: the agent calls
`GetWeatherInfo` and `GetFertilizerRecommendation` before composing its answer, and each response
is grounded in the live sensor data rather than generic model knowledge.
