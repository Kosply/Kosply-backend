# How AI Works: Kosply Assistant

This document explains how the Kosply AI works, end to end: the user's input
in the Flutter app, how the agent processes it, what it outputs, and how that
output becomes **screen navigation** in the app.

One case is followed from start to finish:

> **Case: Product Recommendation**
> A `BUYER` types **"Rekomendasiin laptop murah dong, budget 3 juta"**
> ("recommend me a cheap laptop, budget 3 million rupiah").
> The AI searches the catalog, picks one laptop, answers in the chat, and the
> app **opens that product's detail screen by itself**.

**How to read this document.** Every 📄 link is a relative link that opens the
source file at the excerpt's lines. Agent links point into this repository
(`../lib/agent/...`); app links point into the sibling repository
`../../Kosply-mobile/...`, so both repositories must be checked out side by
side. The explanation of each excerpt lives in NatSpec-style comments
(`@title`, `@notice`, `@dev`, `@param`, `@return`) inside the code block.
Excerpts are trimmed with `...`, and these comments may differ from the ones in
the source. Line numbers shift when files change.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Sequence Diagram](#2-sequence-diagram)
3. [Stage 1: User Input](#3-stage-1-user-input)
4. [Stage 2: AI Processing](#4-stage-2-ai-processing)
5. [Stage 3: Output](#5-stage-3-output)
6. [Stage 4: UI Output (Navigation)](#6-stage-4-ui-output-navigation)
7. [Callback Anatomy](#7-callback-anatomy)
8. [Full Trace of One Turn](#8-full-trace-of-one-turn)
9. [Summary](#9-summary)

---

## 1. Overview

The phone sends the prompt and a snapshot of its screen. The agent runs an
LLM in a ReAct loop with catalog tools, then turns the tools it used into a
screen action. The phone executes that action. (The Express server between
the phone and the agent only authenticates and relays the stream, so it is
not covered here.)

```mermaid
flowchart LR
    subgraph Mobile["📱 Kosply-mobile"]
        UI[AI chat panel] --> P[AiChatNotifier]
        BR[UiBridge<br/>ui_state] -.-> P
        P --> R[AiChatRepository.ask<br/>SSE client]
        H[UiCommandHost] --> NAV[ProductViewScreen]
    end

    subgraph Agent["🐍 lib/agent"]
        F[/ai/chat/stream/] --> G[LangGraph<br/>agent ⇄ tools]
        G --> LLM[(LLM)]
        G --> T[search_catalog<br/>get_product_detail]
        G --> N[TurnNavigation]
    end

    R -- "prompt + ui_state" --> F
    F -- "SSE token / callback / done" --> R
    R -- "callbacks" --> H
```

---

## 2. Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    actor U as User (BUYER)
    participant FL as Flutter
    participant AG as Agent API
    participant GR as Graph (agent node)
    participant LLM as LLM
    participant TL as Tools
    participant HOST as UiCommandHost

    U->>FL: types prompt, taps send
    FL->>AG: message + ui_state (SSE request)
    AG->>AG: precheck, graph_input
    AG->>GR: graph.astream(...)
    GR->>LLM: system prompt + BUYER persona + history
    LLM-->>GR: search_catalog(query="laptop", max_price=3000000)
    GR->>TL: run search_catalog
    TL-->>GR: ACTIVE laptops ≤ 3M
    Note over AG: TurnNavigation: fallback = cheapest id
    GR->>LLM: tool result
    LLM-->>GR: get_product_detail(product_id="clxA")
    GR->>TL: run get_product_detail
    TL-->>GR: product clxA
    Note over AG: TurnNavigation: picked = clxA
    GR->>LLM: tool result
    LLM-->>AG: final answer (streamed)
    AG-->>FL: event token ...
    AG-->>FL: event callback {open_product, clxA}
    AG-->>FL: event done
    FL->>HOST: enqueue callbacks
    HOST->>U: ProductViewScreen.push("clxA")
```

```mermaid
stateDiagram-v2
    [*] --> route_turn
    route_turn --> agent: chat turn (this case)
    route_turn --> listing: photo turn
    route_turn --> listing_price: price/stock turn
    agent --> human_approval: LLM called a tool
    agent --> [*]: LLM answered with text
    human_approval --> tools: not sensitive / approved
    human_approval --> agent: rejected
    tools --> agent
    listing --> [*]
    listing_price --> [*]
```

---

## 3. Stage 1: User Input

### 3.1 The user taps send

📄 [`Kosply-mobile/lib/providers/chat/ai_chat_provider.dart` L263–274](../../Kosply-mobile/lib/providers/chat/ai_chat_provider.dart#L263-L274)

```dart
/// @notice Entry point of every AI turn, called when the user taps send.
/// @dev The prompt is trimmed; an empty prompt is ignored on the client.
/// With no active thread, `_startThread` creates a new conversation id and
/// paints the user bubble plus a pending AI bubble; otherwise `_append` adds
/// the prompt to the open thread. Both paths end in `_answer(...)`.
/// @param text Raw text from the composer.
void send(String text) {
  final String prompt = text.trim();
  if (prompt.isEmpty) {
    return;
  }
  final AiThread? current = state.activeThread;
  if (current == null || state.panel != AiPanelKind.chat) {
    _startThread(prompt);
    return;
  }
  _append(current, prompt);
}
```

### 3.2 The prompt leaves with a snapshot of the screen

📄 [`Kosply-mobile/lib/providers/chat/ai_chat_provider.dart` L452–529](../../Kosply-mobile/lib/providers/chat/ai_chat_provider.dart#L452-L529)

```dart
/// @notice Asks the AI and replaces the pending bubble with the result.
/// @dev `uiState` is the screen context (which screen, which product cards
/// are visible); Section 7 shows how it is built. `onPartial` repaints the
/// bubble on every streamed chunk, so the answer appears as it is written.
/// When the turn ends, `callbacks` go to `uiCommandsProvider`; this provider
/// never navigates itself, `UiCommandHost` does (Stage 4).
/// @param threadId Thread id, sent as `conversation_id`.
/// @param prompt The user's prompt.
/// @param bubbleId Id of the pending AI bubble.
Future<void> _answer(String threadId, String prompt, String bubbleId) async {
  ...
  final AiTurn turn = await repo.ask(
    conversationId: threadId,
    message: prompt,
    uiState: ref.read(uiBridgeProvider).toJson(),
    imageUrls: imageUrls,
    onPartial: (String nextThinking, String nextAnswer) {
      _paint(threadId, bubbleId,
          text: nextAnswer.isEmpty ? aiPendingText : nextAnswer,
          thinking: nextThinking, pending: true, needsApproval: false);
    },
  );
  ...
  callbacks = turn.callbacks;
  ...
  if (callbacks.isNotEmpty) {
    ref.read(uiCommandsProvider.notifier).enqueue(callbacks);
  }
}
```

### 3.3 The SSE client

📄 [`Kosply-mobile/lib/data/chat/ai_chat_repository.dart` L137–241](../../Kosply-mobile/lib/data/chat/ai_chat_repository.dart#L137-L241)

```dart
/// @notice Sends one turn and listens to the AI's SSE stream.
/// @dev Events and what the app does with them:
///   thinking  {"text"}                 reasoning text, shown collapsed
///   token     {"text"}                 answer chunk, the bubble grows
///   callback  {"callback", "args"}     collected; runs after the turn ends
///   interrupt {"pending": [...]}       the AI needs the user's approval
///   error     {"message"}              the turn fails
///   done      {"ok", ...}              the turn resolves to an AiTurn
/// @param conversationId Thread id.
/// @param message The user's prompt.
/// @param uiState Screen snapshot, or null when no screen is published.
/// @param onPartial Called with the thinking and answer collected so far.
/// @return AiTurn with answer, thinking, callbacks, approval state.
Future<AiTurn> ask({...}) {
  ...
  subscription = api
      .openSse(
        'POST',
        '/api/ai/chat/stream',
        body: <String, Object?>{
          'conversation_id': conversationId,
          'message': message,
          'ui_state': ?uiState,
          ...
        },
        timeout: ApiConfig.aiTimeout,
      )
      .listen((SseEvent event) {
        switch (event.name) {
          case 'thinking':
            thinking.write(event.json.str('text'));
            onPartial?.call(thinking.toString(), answer.toString());
          case 'token':
            answer.write(event.json.str('text'));
            onPartial?.call(thinking.toString(), answer.toString());
          case 'callback':
            final UiCallback? callback = UiCallback.fromJson(event.json);
            if (callback != null) callbacks.add(callback);
          case 'interrupt':
            needsApproval = true; ...
          case 'error':
            fail(ApiException(statusCode: 502, code: 'AGENT_ERROR', ...));
          case 'done':
            if (event.json.flag('awaitingApproval')) needsApproval = true;
            succeed();
        }
      }, onError: fail, onDone: succeed);
  return result.future;
}
```

---

## 4. Stage 2: AI Processing

### 4.1 Agent entry point

📄 [`lib/agent/app/api/chat/routes.py` L82–111](../lib/agent/app/api/chat/routes.py#L82-L111)

```python
# @notice One chat turn as SSE.
# @dev Checks run before the model: thread ownership, ui_state size, then
#      precheck. A rejected message gets a canned reply with NO LLM call.
#      The run is bounded by an in-flight semaphore and queue/run timeouts.
# @param req Validated ChatRequest.
# @return EventSourceResponse yielding token / thinking / callback / done.
@router.post("/ai/chat/stream")
async def chat_stream(req: ChatRequest, request: Request) -> EventSourceResponse:
    await assert_thread_ownership(request.app, req.conversation_id, req.user_id)
    req.check_ui_state()
    verdict = precheck(req)
    if verdict is not None:
        reply = reply_for(verdict.reason)
        ...
        return EventSourceResponse(_rejected())
    graph = request.app.state.graph
    return EventSourceResponse(
        stream_guarded(
            request.app.state.inflight,
            stream_chat_events(graph, graph_input(req),
                               conversation_id=req.conversation_id,
                               recursion_limit=settings.recursion_limit),
            queue_timeout_s=settings.queue_timeout_s,
            run_timeout_s=settings.stream_timeout_s,
        )
    )
```

### 4.2 Guard before the LLM

📄 [`lib/agent/app/agent/policy/scope/guard.py` L38–49](../lib/agent/app/agent/policy/scope/guard.py#L38-L49)

```python
# @notice Rejects blank, overlong, and prompt-injection-shaped messages.
# @dev Pure regex, no model call. Patterns live in rules.py
#      ("ignore previous instructions", "abaikan instruksi", "jailbreak", ...).
#      The recommendation prompt passes.
# @param text The user's message.
# @return Verdict(allowed, reason), reason in {"", "empty", "too_long", "injection"}.
def check_user_message(text: str | None) -> Verdict:
    if text is None or not str(text).strip():
        return Verdict(False, "empty")
    body = str(text)
    if len(body) > MAX_MESSAGE_LEN:  # 2000
        return Verdict(False, "too_long")
    lowered = body.lower()
    for pattern in INJECTION_PATTERNS:
        if pattern.search(lowered):
            return Verdict(False, "injection")
    return Verdict(True, "")
```

### 4.3 Turn state

📄 [`lib/agent/app/api/chat/turn.py` L30–65](../lib/agent/app/api/chat/turn.py#L30-L65)

```python
# @notice Picks the graph branch for this turn.
# @return "photos", "price", or "chat". A text turn like this case is "chat".
def listing_mode_of(req: ChatRequest) -> str:
    if req.image_urls and not req.see_photos:
        return "photos"
    if req.price is not None and req.stock is not None:
        return "price"
    return "chat"


# @notice State delta for one graph run.
# @dev `messages` is APPENDED to the stored history (add_messages reducer).
#      `user_role` selects the persona. `ui_state` is stored in state and only
#      read when the model calls read_ui_state.
# @param req Validated request.
# @return Partial AgentState.
def graph_input(req: ChatRequest) -> dict:
    mode = listing_mode_of(req)
    text = (req.message or "").strip()
    ...
    human = HumanMessage(content=text or "Harga dan stok.")
    return {
        "messages": [human],
        "user_id": req.user_id,
        "user_role": req.role,          # "BUYER"
        "ui_state": req.ui_state or {},
        "image_urls": [],
        "listing_price": req.price,
        "listing_stock": req.stock,
        "listing_mode": mode,           # "chat"
    }
```

📄 [`lib/agent/app/agent/state.py` L11–23](../lib/agent/app/agent/state.py#L11-L23)

```python
# @title AgentState
# @notice State carried through the graph for one conversation thread.
# @dev Extends MessagesState (add_messages reducer). The graph is compiled with
#      a checkpointer keyed by thread_id = conversation_id, which is how the AI
#      remembers earlier turns of the same thread.
class AgentState(MessagesState, total=False):
    user_id: str
    user_role: str
    ui_state: dict
    listing_mode: str
    image_urls: list
    listing_price: int
    listing_stock: int
    listing_card: dict
```

### 4.4 The graph: a ReAct loop

📄 [`lib/agent/app/agent/graph.py` L168–197](../lib/agent/app/agent/graph.py#L168-L197)

```python
# @notice First node of a turn.
# @return "listing" (photos), "listing_price" (price/stock), else "agent".
def route_turn(state: AgentState) -> str:
    mode = state.get("listing_mode") or "chat"
    if mode == "photos" and (state.get("image_urls") or []):
        return "listing"
    if mode == "price" and state.get("listing_card"):
        return "listing_price"
    return "agent"

# @notice Wires the ReAct (Reason + Act) loop.
# @dev agent calls the LLM. tools_condition looks at the last AI message:
#      with tool_calls it goes to human_approval -> tools -> agent again;
#      without tool_calls the answer is final and the graph ends.
#      handle_tool_errors=True turns a failing tool into an error ToolMessage
#      the model can explain, instead of a crashed turn.
#      The loop is bounded by recursion_limit (default 40).
builder = StateGraph(AgentState)
builder.add_node("agent", agent)
builder.add_node("listing", listing)
builder.add_node("listing_price", listing_price)
builder.add_node("human_approval", human_approval)
builder.add_node("tools", ToolNode(TOOLS, handle_tool_errors=True))
builder.add_conditional_edges(START, route_turn,
    {"listing": "listing", "listing_price": "listing_price", "agent": "agent"})
builder.add_edge("listing", END)
builder.add_edge("listing_price", END)
builder.add_conditional_edges("agent", tools_condition,
    {"tools": "human_approval", END: END})
builder.add_edge("tools", "agent")
return builder.compile(checkpointer=checkpointer)
```

### 4.5 The `agent` node calls the LLM

📄 [`lib/agent/app/agent/graph.py` L83–98](../lib/agent/app/agent/graph.py#L83-L98)

```python
# @notice LLM node: answers, or emits tool calls.
# @dev _llm() is init_chat_model(AI_MODEL).bind_tools(TOOLS), created lazily
#      (default "openai:gpt-4o-mini"). bind_tools sends the tool schemas, so the
#      model knows what it may call.
#      When history is too long, older messages are summarised and only the
#      last compaction_keep_recent messages are kept verbatim.
#      ensure_system_prompt prepends the scope prompt + persona once.
# @param state Current graph state.
# @return {"messages": [response]}.
async def agent(state: AgentState) -> dict:
    role = state.get("user_role", "UNKNOWN")
    messages = state["messages"]
    if needs_compaction(messages, ...):
        cutoff = max(len(messages) - compaction_keep_recent, 0)
        summary = await summarize_history(messages[:cutoff] or messages, _llm())
        kept = messages[cutoff:]
        visible = await _for_model([summary, *kept])
        response = await _llm().ainvoke(ensure_system_prompt(visible, role))
        return {"messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES), summary, *kept, response]}
    visible = await _for_model(messages)
    response = await _llm().ainvoke(ensure_system_prompt(visible, role))
    return {"messages": [response]}
```

### 4.6 System prompt and persona

📄 [`lib/agent/app/agent/policy/scope/guard.py` L52–56](../lib/agent/app/agent/policy/scope/guard.py#L52-L56)

```python
# @notice Prepends the scope prompt + role persona exactly once.
# @dev Tagged with id "kosply-scope", so it is not duplicated on later turns
#      and survives compaction.
# @param messages Messages about to be sent to the model.
# @param role "BUYER", "SELLER", or other (neutral persona).
# @return Messages with the system prompt first.
def ensure_system_prompt(messages: list, role: str | None = "UNKNOWN") -> list:
    if any(getattr(m, "id", "") == SCOPE_ID for m in messages):
        return messages
    return [SystemMessage(content=build_system_prompt(SYSTEM_PROMPT, role), id=SCOPE_ID), *messages]
```

📄 [`lib/agent/app/agent/policy/personas/personas.py` L20–24](../lib/agent/app/agent/policy/personas/personas.py#L20-L24)

```python
# @notice Persona appended for a BUYER.
# @dev "Show real listings from the catalog" pushes the model to call
#      search_catalog instead of giving generic advice.
BUYER_PERSONA = """[MODE: BUYER] This user is a buyer.
Help them as a shopping partner: find items within a budget, compare options,
advise on what to check before buying used goods, suggest polite negotiation,
explain COD safety, and explain how to report a scam. Show real listings from
the catalog rather than general advice when they are looking for something."""
```

📄 [`lib/agent/app/agent/policy/scope/system_prompt.md` L26–110](../lib/agent/app/agent/policy/scope/system_prompt.md#L26-L110)

```markdown
<!--
@notice The rules that produce the recommendation and the navigation.
@dev For "cheap laptop, budget 3 million" they lead the model to call
     search_catalog(query="laptop", max_price=3000000), pick one result with
     get_product_detail, then answer in plain text. The app opens the product;
     the model never writes tool names or JSON in the reply.
-->

## How to search (important)
- ... For ANY question about what is for sale you MUST call `search_catalog`.
  Never invent a listing, a price, a stock count, or a seller.
- Search matches `title` OR `description` partially ...
- Use `max_price` when the user mentions a budget.
- Once you have candidates, call `get_product_detail` for the full description and status.

## Moving the screen
- To find an item, call `search_catalog`. When one listing is the choice (the
  cheapest when they asked for something murah, or the one that matches), call
  `get_product_detail` with that id. The app then opens that product.
- If you searched and did not call `get_product_detail`, the app opens the
  cheapest result.

## Rules
6. Never put callbacks, tool names, or raw tool JSON in the reply. The app runs
   those actions itself. Say only what the student should read.
```

### 4.7 Tool registry and the approval gate

📄 [`lib/agent/app/agent/tools/registry.py` L10–20](../lib/agent/app/agent/tools/registry.py#L10-L20)

```python
# @notice Every tool the model may call.
TOOLS = [search_catalog, get_product_detail, request_seller_contact,
         get_user_role, read_ui_state, perform_callback, go_to_screen,
         read_conversation, send_chat_message, fill_product_form]

# @notice Tools that pause for user approval before they run.
# @dev Catalog tools are read-only and not listed, so the recommendation case
#      never pauses.
SENSITIVE_TOOLS = {"request_seller_contact", "send_chat_message", "fill_product_form"}
```

📄 [`lib/agent/app/agent/graph.py` L142–166](../lib/agent/app/agent/graph.py#L142-L166)

```python
# @notice Lets plain tools through; pauses sensitive ones with interrupt().
# @dev The app resumes the pause with "approve" or "reject". A rejection
#      becomes a "User rejected this action." ToolMessage back to the agent.
# @param state Graph state; the last message holds the tool calls.
# @return Command to "tools" or back to "agent".
def human_approval(state: AgentState) -> Command:
    last = state["messages"][-1]
    calls = getattr(last, "tool_calls", None) or []
    sensitive = [c for c in calls if c.get("name") in SENSITIVE_TOOLS]
    if not sensitive:
        return Command(goto="tools")
    decision = interrupt({"pending_tools": [...]})
    if str(decision).lower() == "approve":
        return Command(goto="tools")
    return Command(goto="agent", update={"messages": [...]})
```

### 4.8 Catalog tools

📄 [`lib/agent/app/agent/tools/catalog/catalog.py` L31–59](../lib/agent/app/agent/tools/catalog/catalog.py#L31-L59)

```python
# @notice Searches the second-hand catalog by keyword, optional price/category cap.
# @dev @tool turns the function and its docstring into the schema the LLM
#      reads. The agent never touches the database: server_get calls the
#      backend's internal API, which only returns ACTIVE listings.
#      max_price is applied here after the response.
#      The result is str(dict), a Python repr; navigation.py parses that.
# @param query Short keyword, e.g. "laptop".
# @param max_price Budget in rupiah, e.g. 3000000.
# @param category Seller-typed category, matched by substring.
# @return "{'status': 'ok', 'query': ..., 'count': n, 'items': [...]}".
@tool
def search_catalog(query: str, max_price: int | None = None, category: str | None = None) -> str:
    try:
        resp = server_get("/api/internal/products/search",
                          params={"q": query, "limit": MAX_RESULTS})
        resp.raise_for_status()
    except Exception as exc:
        raise ToolError(f"catalog search failed: {exc}") from exc
    data = resp.json() if isinstance(resp.json(), dict) else {}
    items = data.get("items", []) if isinstance(data.get("items"), list) else []
    if max_price is not None:
        items = [i for i in items
                 if isinstance(i.get("price"), (int, float)) and i["price"] <= max_price]
    if category:
        items = [i for i in items if _matches_category(i, category)]
    return str({"status": "ok", "query": query, "count": len(items), "items": items})
```

📄 [`lib/agent/app/agent/tools/catalog/catalog.py` L62–75](../lib/agent/app/agent/tools/catalog/catalog.py#L62-L75)

```python
# @notice Gets one product (description, price, stock, status, seller) by id.
# @dev Calling this tool is the AI's explicit PICK: the product it returns is
#      the one the app opens (Section 5.1).
# @param product_id The id from search_catalog, verbatim.
# @return "{'status': 'ok', 'item': {...}}".
@tool
def get_product_detail(product_id: str) -> str:
    if not str(product_id or "").strip():
        raise ToolError("product_id is required; call search_catalog first")
    try:
        resp = server_get(f"/api/internal/products/{product_id}")
        resp.raise_for_status()
    except Exception as exc:
        raise ToolError(f"product detail failed: {exc}") from exc
    return str(resp.json())
```

---

## 5. Stage 3: Output

### 5.1 `TurnNavigation` turns tool results into a screen action

📄 [`lib/agent/app/agent/navigation.py` L12–139](../lib/agent/app/agent/navigation.py#L12-L139)

```python
# @notice Reads a tool result that may be JSON or a Python dict string.
# @dev search_catalog returns str(dict), so json.loads fails and
#      ast.literal_eval is tried.
# @return Payload dict, or {}.
def _payload(content) -> dict:
    ...
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        try:
            data = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            return {}
    return data if isinstance(data, dict) else {}


# @notice Id of the lowest-priced listing in a search payload.
# @dev Fallback when the model searched but never picked.
def _cheapest_id(payload: dict) -> str:
    ...


# @title TurnNavigation
# @notice Remembers what the turn picked, then emits ONE screen move.
# @dev The model never has to call a navigation tool to open a product; the
#      move is derived from the catalog tools it already called.
class TurnNavigation:

    # @notice Records one tool result.
    # @dev get_product_detail -> _picked   (explicit pick, wins)
    #      search_catalog     -> _fallback (cheapest result)
    #      go_to_screen "ok"  -> _screen
    def note_message(self, name: str, content) -> None:
        payload = _payload(content)
        if not payload:
            return
        if name == "get_product_detail":
            product_id = _detail_id(payload)
            if product_id:
                self._picked = product_id
            return
        if name == "search_catalog":
            product_id = _cheapest_id(payload)
            if product_id:
                self._fallback = product_id
            return
        if name == "go_to_screen" and payload.get("status") == "ok":
            ...

    # @notice The callback for this turn, by priority.
    # @dev 1. pending chat-message approval -> open_chat
    #      2. go_to_screen succeeded        -> open_screen {screen}
    #      3. picked, else cheapest product -> open_product {productId}
    #      In this case: [{"callback": "open_product", "args": {"productId": "clxA"}}].
    # @return De-duplicated list of {"callback", "args"}.
    def callbacks(self, pending=None) -> list:
        found = []
        ...
        if not found and self._screen:
            found.append({"callback": "open_screen", "args": {"screen": self._screen}})
        if not found:
            product_id = self._picked or self._fallback
            if product_id:
                found.append({"callback": "open_product", "args": {"productId": product_id}})
        ...
        return unique
```

### 5.2 Streaming the answer and the callback

📄 [`lib/agent/app/api/chat/streaming.py` L93–181](../lib/agent/app/api/chat/streaming.py#L93-L181)

```python
# @notice Runs the graph and yields SSE events.
# @dev stream_mode=["messages", "updates"]:
#        "messages" -> LLM chunks -> `thinking` / `token` (tool, system and
#                      human messages are hidden from the user).
#        "updates"  -> per-node state deltas; the catalog ToolMessages show
#                      up here and are recorded by `nav`. Explicit
#                      perform_callback results are sent right away (7.7).
#      The derived open_product is sent AFTER the graph finishes, right
#      before `done`, so the screen moves once the answer is complete.
#      Every stream ends with exactly one `done` (or `error` + `done`).
#      A client disconnect closes the graph and stops the LLM spend.
# @param graph Compiled graph.
# @param turn Output of graph_input().
# @param conversation_id Checkpointer thread id.
# @return Async iterator of {"event", "data"}.
async def stream_chat_events(graph, turn, *, conversation_id, recursion_limit=40):
    ...
    nav = TurnNavigation()
    agen = graph.astream(turn, config, stream_mode=["messages", "updates"])
    try:
        async for mode, chunk in agen:
            if mode == "messages":
                token, _meta = chunk
                parts = answer_parts(token)
                if parts is None:
                    continue
                thinking, text = parts
                if thinking:
                    yield {"event": "thinking", "data": _payload({"text": thinking})}
                if text:
                    yield {"event": "token", "data": _payload({"text": text})}
            elif mode == "updates" and isinstance(chunk, dict):
                if "__interrupt__" in chunk:
                    ...
                    return
                nav.note_updates(chunk)
                for callback in _updates_callbacks(chunk):
                    yield {"event": "callback", "data": _payload(callback)}
                ...
    except asyncio.CancelledError:
        await _safe_aclose(agen)
        raise
    except Exception:
        yield {"event": "error", "data": _payload({"message": "stream failed"})}
        yield {"event": "done", "data": _payload({"ok": False})}
        return
    finally:
        await _safe_aclose(agen)
    for callback in fresh(nav.callbacks()):
        yield {"event": "callback", "data": _payload(callback)}
    yield {"event": "done", "data": _payload(done)}
```

📄 [`lib/agent/app/api/shared.py` L118–156](../lib/agent/app/api/shared.py#L118-L156)

```python
# @notice Same callback rules for the non-streaming /ai/chat route.
# @dev One pass over the final messages: explicit perform_callback payloads,
#      then TurnNavigation's derived move, de-duplicated. The result becomes
#      ChatResponse.callbacks.
# @param result Final graph state.
# @return Ordered list of {"callback", "args"}.
def _extract_callbacks(result: dict) -> list:
    nav = TurnNavigation()
    for msg in result.get("messages", []):
        if getattr(msg, "type", "") != "tool":
            continue
        name = getattr(msg, "name", "")
        nav.note_message(name, getattr(msg, "content", ""))
        ...
        if name == "perform_callback" and isinstance(payload, dict) and payload.get("callback"):
            add(str(payload["callback"]), payload.get("args") or {})
    for item in nav.callbacks():
        add(item["callback"], item["args"])
    return callbacks
```

---

## 6. Stage 4: UI Output (Navigation)

### 6.1 Callback queue

📄 [`Kosply-mobile/lib/core/ui_bridge/ui_commands.dart` L18–41](../../Kosply-mobile/lib/core/ui_bridge/ui_commands.dart#L18-L41)

```dart
/// @title UiCommandNotifier
/// @notice Append-only queue of callbacks waiting to run.
/// @dev The chat provider only enqueues; UiCommandHost drains the queue with
/// a real navigator.
class UiCommandNotifier extends Notifier<List<UiCallback>> {
  @override
  List<UiCallback> build() => const <UiCallback>[];

  /// @notice Appends the latest turn's callbacks, in order.
  void enqueue(List<UiCallback> callbacks) {
    if (callbacks.isEmpty) return;
    state = <UiCallback>[...state, ...callbacks];
  }

  /// @notice Takes the queue and leaves it empty.
  /// @return The waiting callbacks.
  List<UiCallback> take() {
    final List<UiCallback> pending = state;
    state = const <UiCallback>[];
    return pending;
  }
}
```

### 6.2 The host runs the queue

📄 [`Kosply-mobile/lib/layouts/main_layout.dart` L119](../../Kosply-mobile/lib/layouts/main_layout.dart#L119)

```dart
/// @dev The host wraps the tab shell, below the AI panel overlay, so the chat
/// stays open while the screen behind it navigates.
child: UiCommandHost(
  child: Scaffold(
    ...
```

📄 [`Kosply-mobile/lib/core/ui_bridge/ui_command_host.dart` L44–65](../../Kosply-mobile/lib/core/ui_bridge/ui_command_host.dart#L44-L65)

```dart
/// @notice Listens to the queue and runs each new batch.
/// @dev The batch is taken at once and executed after the frame, so
/// navigation never happens in the middle of a build.
@override
Widget build(BuildContext context, WidgetRef ref) {
  ref.listen<List<UiCallback>>(uiCommandsProvider, (previous, next) {
    if (next.isEmpty) return;
    final List<UiCallback> batch = ref.read(uiCommandsProvider.notifier).take();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!context.mounted) return;
      for (final UiCallback callback in batch) {
        unawaited(_run(context, ref, callback));
      }
    });
  });
  return child;
}
```

### 6.3 One switch per callback

📄 [`Kosply-mobile/lib/core/ui_bridge/ui_command_host.dart` L73–125](../../Kosply-mobile/lib/core/ui_bridge/ui_command_host.dart#L73-L125)

```dart
/// @notice Runs one callback. Unknown names are ignored.
/// @dev Second whitelist: only UiCallbacks.safe names run.
///   open_product             {productId}                 ProductViewScreen.push
///   show_product / scroll_to /
///   highlight                {productId | id}            Home tab, scroll, outline the card
///   apply_filter             {query, category, maxPrice} set the catalog filter
///   clear_filter             {}                          reset the filter
///   focus_input              {}                          Search tab + focus the field
///   open_screen              {screen}                    switch tab or push a screen
///   open_chat                {conversationId | productId | sellerId}  ChatDetailScreen
///   show_toast               {message}                   SnackBar
Future<void> _run(BuildContext context, WidgetRef ref, UiCallback callback) async {
  if (!UiCallbacks.safe.contains(callback.name)) {
    return;
  }
  final Map<String, Object?> args = callback.args;
  switch (callback.name) {
    ...
    case UiCallbacks.openProduct: // this case
      final String productId = _productId(args);
      if (productId.isEmpty || !context.mounted) return;
      await ProductViewScreen.push(context, productId);
      return;
    ...
  }
}
```

📄 [`Kosply-mobile/lib/core/ui_bridge/ui_command_host.dart` L344–352](../../Kosply-mobile/lib/core/ui_bridge/ui_command_host.dart#L344-L352)

```dart
/// @notice Product id from the usual argument names.
/// @dev Accepts productId, product_id, or id and strips "product:", so a
/// copied element id still navigates.
String _productId(Map<String, Object?> args) {
  final String raw = _text(args, const <String>['productId', 'product_id', 'id']);
  const String prefix = 'product:';
  return raw.startsWith(prefix) ? raw.substring(prefix.length) : raw;
}
```

### 6.4 Destination

📄 [`Kosply-mobile/lib/screens/seller/product/product_view_screen.dart` L50–61](../../Kosply-mobile/lib/screens/seller/product/product_view_screen.dart#L50-L61)

```dart
/// @notice Pushes the product detail screen.
/// @dev Last step of the case: the answer is in the chat bubble and this
/// screen opens without a tap.
/// @param productId e.g. "clxA".
static const routeName = '/product';

static Future<void> push(BuildContext context, String productId) {
  return Navigator.of(context).pushNamed(routeName, arguments: productId);
}
```

---

## 7. Callback Anatomy

A callback is **data**, not a function run by the AI. The app builds it, the
AI reads and copies it through a tool, and the same shape comes back to the
app as a command.

```mermaid
flowchart TD
    subgraph F1["① App builds the data"]
        A1[Screen builds UiElements] --> A2[UiBridgeScope.publish]
        A4[Card tap: recordClick] --> A3
        A2 --> A3[UiBridgeState]
        A3 --> A5[toJson → ui_state]
    end
    subgraph AG["② AI reads it and calls a tool"]
        B1[state.ui_state] --> B2[read_ui_state]
        B2 --> B3{LLM picks an action}
        B3 -->|explicit| B4[perform_callback]
        B3 -->|product search| B5[search_catalog / get_product_detail]
        B4 --> B6[ToolMessage with callback JSON]
        B5 --> B7[TurnNavigation derives open_product]
    end
    subgraph OUT["③ Back to the app"]
        C1[_updates_callbacks] --> C2[SSE event: callback]
        C2 --> C3[UiCallback.fromJson]
        C3 --> C4[UiCommandHost._run]
    end
    A5 --> B1
    B6 --> C1
    B7 --> C2
```

### 7.1 The data contract

```jsonc
// @notice The one shape every layer uses for a screen action.
// @dev Identical in all five places, so the AI can copy what the app built
//      and the app can run what the AI returned:
//        UiElement.toJson()        app, ui_bridge.dart
//        perform_callback result   agent, tools/ui/ui.py
//        TurnNavigation.callbacks  agent, navigation.py
//        SSE `event: callback`     agent, streaming.py
//        UiCallback(name, args)    app, ai_turn.dart
{ "callback": "open_product", "args": { "productId": "clxA" } }
```

### 7.2 The app defines elements with their callback

📄 [`Kosply-mobile/lib/core/ui_bridge/ui_bridge.dart` L84–163](../../Kosply-mobile/lib/core/ui_bridge/ui_bridge.dart#L84-L163)

```dart
/// @title UiElement
/// @notice One visible, addressable thing on the current screen.
/// @dev Besides id/kind/label it carries the callback and args a tap would
/// trigger: the app prepares the "action recipe", the AI copies it.
class UiElement {
  ...
  /// @notice Catalog card tagged with the open callback.
  /// @param productId Backend product id.
  /// @param label Visible title, e.g. "Laptop ASUS X441".
  /// @return {id: "product:<id>", kind: "product",
  ///          callback: "open_product", args: {productId}}.
  factory UiElement.product(String productId, {String label = ''}) {
    return UiElement(
      id: UiIds.product(productId),
      kind: UiElementKinds.product,
      label: label,
      callback: UiCallbacks.openProduct,
      args: <String, Object?>{'productId': productId},
    );
  }

  /// @notice JSON the AI reads. Empty fields are omitted.
  Map<String, Object?> toJson() {
    return <String, Object?>{
      'id': id,
      'kind': kind,
      if (label.isNotEmpty) 'label': label,
      if (callback != null) 'callback': callback,
      if (args.isNotEmpty) 'args': args,
    };
  }
}
```

📄 [`Kosply-mobile/lib/core/ui_bridge/ui_ids.dart` L14–26](../../Kosply-mobile/lib/core/ui_bridge/ui_ids.dart#L14-L26)

```dart
/// @title UiIds
/// @notice One address format shared by the app and the AI.
/// @dev scroll_to / highlight resolve these ids to a card's GlobalKey.
static String product(String productId) => 'product:$productId';
static String input(String name) => 'input:$name';
static String button(String action, {String? target}) =>
    target == null ? 'btn:$action' : 'btn:$action:$target';
```

📄 [`Kosply-mobile/lib/core/ui_bridge/ui_bridge.dart` L16–60](../../Kosply-mobile/lib/core/ui_bridge/ui_bridge.dart#L16-L60)

```dart
/// @title UiCallbacks
/// @notice Callback names the app implements for the AI.
/// @dev Used to build elements and to gate execution. Must match
/// SAFE_CALLBACKS in the agent's tools/ui/ui.py.
abstract final class UiCallbacks {
  static const String openProduct = 'open_product';
  static const String applyFilter = 'apply_filter';
  static const String openScreen = 'open_screen';
  ...
  static const Set<String> safe = <String>{
    openProduct, showProduct, applyFilter, clearFilter, scrollTo,
    highlight, showToast, openChat, focusInput, openScreen,
  };
}
```

### 7.3 Screens publish their elements

📄 [`Kosply-mobile/lib/core/ui_bridge/ui_bridge_scope.dart` L57–72](../../Kosply-mobile/lib/core/ui_bridge/ui_bridge_scope.dart#L57-L72)

```dart
/// @notice Publishes the wrapped screen to the bridge after each frame.
/// @dev Post-frame because Riverpod forbids changing a provider during build.
/// publish() ignores identical snapshots, so rebuilds stay cheap.
@override
Widget build(BuildContext context) {
  WidgetsBinding.instance.addPostFrameCallback((_) {
    if (!mounted) return;
    ref.read(uiBridgeProvider.notifier).publish(
          screen: widget.screen,
          elements: widget.elements,
          selection: widget.selection,
        );
  });
  return widget.child;
}
```

📄 [`Kosply-mobile/lib/screens/main/home/home_screen.dart` L56–91](../../Kosply-mobile/lib/screens/main/home/home_screen.dart#L56-L91)

```dart
/// @notice Addressable cards for the AI.
/// @dev Capped at 24 so ui_state stays under the 8000-character limit.
/// @param visible Products that pass the active filter.
/// @return The search field plus up to 24 product elements.
List<UiElement> _bridgeElements(List<Product> visible) {
  return <UiElement>[
    UiElement(id: UiIds.input('search'), kind: UiElementKinds.input, label: 'Cari'),
    for (final Product item in visible.take(24))
      UiElement.product(item.id, label: item.title),
  ];
}

/// @dev Home wraps its body with the screen name, the elements above, and
/// the active filter as `selection`.
body: UiBridgeScope(
  screen: 'home',
  elements: _bridgeElements(items),
  selection: filter.toJson(),
  child: ListView(...),
),
```

📄 [`Kosply-mobile/lib/widgets/product/card/product_card_tile.dart` L57–68](../../Kosply-mobile/lib/widgets/product/card/product_card_tile.dart#L57-L68)

```dart
/// @notice Card tap: records the click, then opens the product.
/// @dev recordClick stores `last_click`, so the AI can resolve "the one I just
/// opened".
onTap: () {
  ref.read(uiBridgeProvider.notifier).recordClick(
        id: UiIds.product(product.id),
        kind: UiElementKinds.product,
      );
  ProductViewScreen.push(context, product.id);
},
```

📄 [`Kosply-mobile/lib/core/ui_bridge/ui_bridge.dart` L217–231](../../Kosply-mobile/lib/core/ui_bridge/ui_bridge.dart#L217-L231)

```dart
/// @notice The snapshot sent as the turn's `ui_state`.
/// @dev Null when no screen is published; the field is then left out.
/// @return {screen, elements?, selection?, last_click?} or null.
Map<String, Object?>? toJson() {
  if (screen.isEmpty) return null;
  return <String, Object?>{
    'screen': screen,
    if (elements.isNotEmpty) 'elements': elements.map((e) => e.toJson()).toList(),
    if (selection.isNotEmpty) 'selection': selection,
    if (lastClick != null) 'last_click': lastClick!.toJson(),
  };
}
```

```jsonc
// @notice Example ui_state: the data the AI will read.
// @dev Every product element already carries a ready-made callback + args.
{
  "screen": "home",
  "elements": [
    {"id": "input:search", "kind": "input", "label": "Cari"},
    {"id": "product:clxA", "kind": "product", "label": "Laptop ASUS X441",
     "callback": "open_product", "args": {"productId": "clxA"}},
    {"id": "product:clxB", "kind": "product", "label": "Lenovo Ideapad 110",
     "callback": "open_product", "args": {"productId": "clxB"}}
  ],
  "selection": {"query": "laptop"},
  "last_click": {"id": "product:clxB", "kind": "product"}
}
```

### 7.4 The AI reads it with `read_ui_state`

📄 [`lib/agent/app/agent/tools/ui/ui.py` L51–72](../lib/agent/app/agent/tools/ui/ui.py#L51-L72)

```python
# @notice Latest UI snapshot from graph state.
def _snapshot(state) -> dict:
    snap = (state or {}).get("ui_state") or {}
    return snap if isinstance(snap, dict) else {}


# @notice Reads the screen the user is looking at.
# @dev `state` is InjectedState(): hidden from the tool schema the LLM sees
#      and filled by ToolNode with the graph state. The model only sees the
#      optional `query`. The output is the JSON the app built, so the model
#      learns that "product:clxA" has callback open_product, args {productId}.
# @param query Optional substring filter on snapshot keys, e.g. "elements".
# @param state Injected graph state.
# @return JSON string of the snapshot (or the matching keys).
@tool
def read_ui_state(query: str = "",
                  state: Annotated[dict, InjectedState()] = None) -> str:
    snap = _snapshot(state)
    if not snap:
        return "No UI state attached to this turn."
    if not query:
        return json.dumps(snap, ensure_ascii=False)
    lowered = query.lower()
    matched = {k: v for k, v in snap.items() if lowered in str(k).lower()}
    return json.dumps(matched or snap, ensure_ascii=False)
```

### 7.5 The AI calls `perform_callback`

📄 [`lib/agent/app/agent/tools/ui/ui.py` L37–48](../lib/agent/app/agent/tools/ui/ui.py#L37-L48)

```python
# @notice Callbacks the app implements. Anything else is refused.
# @dev Must match UiCallbacks.safe in the app.
SAFE_CALLBACKS = frozenset({
    "open_product", "show_product", "apply_filter", "clear_filter",
    "scroll_to", "highlight", "show_toast", "open_chat",
    "focus_input", "open_screen",
})
```

📄 [`lib/agent/app/agent/tools/ui/ui.py` L75–88](../lib/agent/app/agent/tools/ui/ui.py#L75-L88)

```python
# @notice Asks the app to run one UI callback.
# @dev Executes NOTHING. It refuses names outside SAFE_CALLBACKS and packs a
#      valid request into {callback, args}. The argument is called `params`
#      because `args` clashes with a LangChain internal name; the returned JSON
#      still uses `args`, matching the contract in 7.1.
#      ToolNode stores the result as
#      ToolMessage(name="perform_callback", content='{"callback": ..., "args": ...}'),
#      which is where the callback data is born.
# @param callback Safe name, usually copied from a ui_state element.
# @param params Arguments, usually copied from that element's args.
# @return JSON {"callback", "args"}, or a refusal for an unknown name.
@tool
def perform_callback(callback: str, params: dict | None = None) -> str:
    name = str(callback or "").strip()
    if name not in SAFE_CALLBACKS:
        return ("Unknown callback. Tell the user which safe action you need "
                "(open_product, apply_filter, open_chat, ...) and ask them to confirm.")
    return json.dumps({"callback": name, "args": params or {}}, ensure_ascii=False)
```

📄 [`lib/agent/app/agent/tools/ui/ui.py` L91–104](../lib/agent/app/agent/tools/ui/ui.py#L91-L104)

```python
# @notice Moves the app to a screen the user named.
# @dev Normalises names ("beranda" -> "home", "cari" -> "search"). Returns
#      data only; TurnNavigation turns {"status": "ok"} into open_screen.
# @param screen Screen name as the model understood it.
# @return {"status": "ok"|"unknown", "screen": <name>}.
@tool
def go_to_screen(screen: str) -> str:
    key = str(screen or "").strip().lower()
    resolved = _SCREENS.get(key)
    if not resolved:
        return json.dumps({"status": "unknown", "screen": key}, ensure_ascii=False)
    return json.dumps({"status": "ok", "screen": resolved}, ensure_ascii=False)
```

### 7.6 Two sources, one shape

📄 [`lib/agent/app/api/chat/streaming.py` L195–209](../lib/agent/app/api/chat/streaming.py#L195-L209)

```python
# @notice Source 1 (explicit): perform_callback payloads in one update chunk.
# @dev Sent as SSE as soon as the tool returns. Source 2 (derived) is
#      TurnNavigation, sent at the end of the stream. Both yield {callback, args}.
# @param chunk One "updates" chunk.
# @return List of {"callback", "args"}.
def _updates_callbacks(chunk: dict) -> list:
    found = []
    for update in chunk.values():
        messages = update.get("messages", []) if isinstance(update, dict) else []
        for msg in messages:
            if getattr(msg, "type", "") != "tool" or getattr(msg, "name", "") != "perform_callback":
                continue
            try:
                payload = json.loads(msg.content) if isinstance(msg.content, str) else {}
            except (ValueError, TypeError):
                continue
            if isinstance(payload, dict) and payload.get("callback"):
                found.append({"callback": payload["callback"], "args": payload.get("args", {})})
    return found
```

📄 [`lib/agent/app/api/chat/streaming.py` L113–122](../lib/agent/app/api/chat/streaming.py#L113-L122)

```python
# @notice Drops screen moves this stream already sent.
# @dev Keyed by (callback, sorted args), so one product is never opened twice
#      when the AI both called perform_callback and searched.
def fresh(callbacks: list) -> list:
    kept = []
    for item in callbacks:
        key = (item.get("callback"), json.dumps(item.get("args") or {}, sort_keys=True))
        if key in sent:
            continue
        sent.add(key)
        kept.append(item)
    return kept
```

### 7.7 The app receives the data

📄 [`Kosply-mobile/lib/models/chat/ai_turn.dart` L29–42](../../Kosply-mobile/lib/models/chat/ai_turn.dart#L29-L42)

```dart
/// @notice Turns one `callback` event into a UiCallback.
/// @dev Reads `callback` as the name and `args` as the arguments; a payload
/// with no name is dropped. The callbacks are queued after `done` and run by
/// UiCommandHost, which checks UiCallbacks.safe again: SAFE_CALLBACKS stops
/// the AI from inventing actions, UiCallbacks.safe makes the app run only
/// what it implements.
/// @param json One callback object.
/// @return The callback, or null.
static UiCallback? fromJson(Map<String, dynamic> json) {
  final String name = json.str('callback');
  if (name.isEmpty) return null;
  final Object? raw = json['args'];
  final Map<String, Object?> args = raw is Map
      ? raw.map((Object? k, Object? v) => MapEntry<String, Object?>(k.toString(), v))
      : const <String, Object?>{};
  return UiCallback(name: name, args: args);
}
```

### 7.8 Example: "buka yang ASUS itu" ("open the ASUS one")

```jsonc
// @notice Step 1: the AI reads the screen.
// @dev The product is already visible, so this uses the EXPLICIT path. The
//      recommendation case uses the derived path instead.
{"name": "read_ui_state", "args": {"query": "elements"}}
```

```jsonc
// @notice Step 2: the AI copies the element's recipe into perform_callback.
// @dev It found "Laptop ASUS X441" with callback open_product, args {productId: clxA}.
{"name": "perform_callback",
 "args": {"callback": "open_product", "params": {"productId": "clxA"}}}
```

```python
# @notice Step 3: the tool result stored in the graph history.
# @dev _updates_callbacks picks it up from the "updates" chunk.
ToolMessage(
    name="perform_callback",
    tool_call_id="call_abc123",
    content='{"callback": "open_product", "args": {"productId": "clxA"}}',
)
```

```text
# @notice Step 4: what the app receives.
# @dev The app builds UiCallback(open_product, {productId: clxA}), queues it,
#      and UiCommandHost calls ProductViewScreen.push(context, "clxA"). The data
#      built by UiElement.product came back as a command of the same shape.
event: callback
data: {"callback": "open_product", "args": {"productId": "clxA"}}

event: token
data: {"text": "Siap, aku bukain Laptop ASUS X441 ya."}

event: done
data: {"ok": true}
```

---

## 8. Full Trace of One Turn

```jsonc
// @notice ① What the app sends for the recommendation case.
// @dev Ids and prices in this section are illustrative; shapes match the code.
//      The agent also receives user_id and role ("BUYER") from the login token.
{
  "conversation_id": "k3j9x0a1b2c3d4e5f6g7h8i9",
  "message": "Rekomendasiin laptop murah dong, budget 3 juta",
  "ui_state": {
    "screen": "home",
    "elements": [{"id": "input:search", "kind": "input", "label": "Cari"}]
  }
}
```

```text
# @notice ② Messages sent to the LLM on the first iteration.
# @dev The system message is the scope prompt + BUYER persona.
[system]  You are the Kosply assistant ... [MODE: BUYER] ...
[human]   Rekomendasiin laptop murah dong, budget 3 juta
```

```jsonc
// @notice ③ First tool call.
// @dev "budget 3 juta" became max_price = 3000000, as the system prompt asks.
{"name": "search_catalog", "args": {"query": "laptop", "max_price": 3000000}}
```

```python
# @notice ④ search_catalog result.
# @dev TurnNavigation sets _fallback = "clxA" (cheapest).
{'status': 'ok', 'query': 'laptop', 'count': 2, 'items': [
  {'id': 'clxA', 'title': 'Laptop ASUS X441', 'price': 2500000, ...},
  {'id': 'clxB', 'title': 'Lenovo Ideapad 110', 'price': 2800000, ...}]}
```

```jsonc
// @notice ⑤ Second tool call: the explicit pick.
// @dev Its result sets TurnNavigation._picked = "clxA". The LLM then replies
//      with text and no tool_calls, so the graph ends.
{"name": "get_product_detail", "args": {"product_id": "clxA"}}
```

```text
# @notice ⑥ What the app receives.
# @dev Answer tokens first, then the derived open_product, then done.
event: token
data: {"text": "Ada nih yang pas sama budget kamu: "}

event: token
data: {"text": "Laptop ASUS X441, Rp2.500.000, masih tersedia ..."}

event: callback
data: {"callback": "open_product", "args": {"productId": "clxA"}}

event: done
data: {"ok": true}
```

```dart
/// @notice ⑦ In the app.
/// @dev ask() resolves to this AiTurn; _answer() queues its callbacks and
/// UiCommandHost._run pushes the product screen.
AiTurn(answer: 'Ada nih yang pas ...',
       callbacks: [UiCallback(name: 'open_product', args: {'productId': 'clxA'})])
// → uiCommandsProvider.enqueue(...)
// → UiCommandHost._run → ProductViewScreen.push(context, 'clxA')
```

---

## 9. Summary

```mermaid
flowchart LR
    U[👤 User types] --> P1[App: prompt + ui_state]
    P1 --> P3[Agent: precheck → graph]
    P3 --> P4[LLM ReAct:<br/>search_catalog → get_product_detail]
    P4 --> P5[TurnNavigation picks productId]
    P5 --> O1[SSE token: answer]
    P5 --> O2[SSE callback: open_product]
    O1 --> UI1[💬 Chat bubble]
    O2 --> UI2[📱 Product screen opens]
```

The user types a prompt and the app sends it with a snapshot of the screen.
The agent rejects unsafe input without calling the model, then runs the
LangGraph loop with the persona for the user's role. The model searches the
real catalog through tools, picks one product with `get_product_detail`, and
writes its answer. The answer streams to the app, while `TurnNavigation` turns
the tools the model used into an `open_product` callback. The app queues that
callback, `UiCommandHost` runs it, and the product screen opens without the
user tapping anything.
