Dec 8, 2026
langgraph
langgraph v1.3.0
Python 3.11 or later required: langgraph 1.3 drops Python 3.10 support, matching langchain-core 1.8. Upgrade Python before upgrading this package. (#9977)
Stable ids for id-less input messages: When configurable["run_id"] is a UUID, root-graph input messages with no id (or "") get a deterministic uuid5 derived from that run id, channel, and index. Servers can find those messages without reading checkpoints. The trace run_id in the config is not used. Without a UUID configurable["run_id"], or when the derived id is already on the thread, ids stay random. (#9991)
May 12, 2026
langgraph
langgraph v1.2.0
This release adds finer-grained control over node execution (timeouts, error recovery, and graceful shutdown), a new channel type that cuts checkpoint overhead for long-running threads, and a new content-block-centric streaming API (v3) with typed, per-channel projections.
DeltaChannel (beta): A new channel type that stores only the incremental delta at each step rather than re-serializing the full accumulated value. Most useful for channels that grow large over time, for example a message list in a long-running thread. Use snapshot_frequency=K to write a full snapshot every K steps and bound read latency.
Per-node timeouts: Pass timeout= to add_node to cap how long a single attempt may run. Set a hard wall-clock limit (run_timeout), an idle limit that resets on progress (idle_timeout), or both via TimeoutPolicy. When the limit fires, LangGraph raises NodeTimeoutError, clears writes from that attempt, and hands off to the retry policy. Async nodes only.
Node-level error handlers: Pass error_handler= to add_node to run a recovery function after all retries are exhausted. The handler receives a typed NodeError and can return a Command to update state and route to a different node, useful for Saga/compensation patterns.
Graceful shutdown: Stop an in-flight run cooperatively after the current superstep completes, and save a resumable checkpoint. Create a RunControl and call request_drain() from any thread; the run raises GraphDrained and can be resumed later with the same config.
New event streaming API (beta): Pass version="v3" to stream_events() / astream_events() for a content-block-centric protocol with typed, per-channel projections (run.values, run.messages, run.lifecycle, run.subgraphs) plus opt-in transformers for updates, custom events, checkpoints, tasks, and debug. run.messages yields one ChatModelStream per LLM call with typed sub-projections for text, reasoning, tool calls, and usage. version="v1" and version="v2" are unchanged.
Timeouts and error handlers are Python-only; retry policies continue to work in both Python and TypeScript.
Mar 10, 2026
langgraph
langgraph v1.1.0
Type-safe streaming (version="v2"): Pass version="v2" to stream() / astream() for unified StreamPart output with type, ns, and data keys on every chunk. Each mode has its own TypedDict, all importable from langgraph.types. See streaming docs.
Type-safe invoke (version="v2"): Pass version="v2" to invoke() / ainvoke() to get a GraphOutput object with .value and .interrupts attributes. See invoke docs.
Pydantic and dataclass coercion: With version="v2", invoke() and values-mode stream output are automatically coerced to your declared Pydantic model or dataclass type.
Fixed time travel with interrupts and subgraphs: Replays no longer reuse stale RESUME values, and subgraphs correctly restore the checkpoint for the parent’s historical state.
Fully backwards compatible: version="v2" is opt-in.



=======================================

langchain v1.7.0
PIIMiddleware output redaction before streaming: With apply_to_output=True, PIIMiddleware redacts the model reply before it is written to state or emitted by stream(). Tokens no longer stream; the reply arrives as one message. Traces and astream_events v1/v2 still see the raw reply. Earlier versions redacted agent state after the model call but left stream() output unchanged.
Deprecated agent v3 event streaming hooks: The transformers parameter on create_agent and AgentMiddleware.transformers are deprecated and will be removed in 2.0.0. internal_call_metadata() and InternalCallTransformer are deprecated and will be removed in 1.8.0. These APIs only apply to stream_events(version="v3"), which is itself deprecated. Write custom data with get_stream_writer() and read it with stream_mode="custom" instead.
Middleware trace input performance: When a middleware trace policy omits inputs (omit_payload), the agent skips preparing those inputs for the span, reducing overhead on middleware-heavy agents.
Dec 10, 2026
langchain
langchain v1.6.0
Tool search (beta): ToolSearchMiddleware lets agents discover tools on demand instead of sending every tool schema up front. Use keyword or embedding search on the client, or native search on supported Anthropic and OpenAI models.
Selective model fallback: Set fallback_on in ModelFallbackMiddleware to exception types or a predicate. Exceptions that do not match propagate without trying another model.
MCP timeouts and recovery: Clients created by MCPAdapter use a five-minute timeout per request. Tool-call timeouts and dropped connections reach the model as error ToolMessages instead of ending the run.
Nov 11, 2026
langchain
langchain v1.5.0
LangChain 1.5 adds decision models and decision-driven middleware. This entry also highlights recent improvements across core and integration packages since LangChain 1.4.0.
Python 3.11 or later required: langchain 1.5 and langchain-core 1.8 drop Python 3.10 support. Upgrade Python before upgrading these packages.
Decisions API: langchain_core.decisions introduces BaseDecisionModel for typed, probabilistic answers about text, messages, and structured state. Questions support binary judgments (Noul), categorical choices (Choice), ordinal scores (Score), and bounding boxes (Box). (langchain#41765)
Decision-driven middleware (beta): ModelRouterMiddleware selects a model for each run from your configured choices and instructions. AutoModeMiddleware classifies configured tool calls and blocks those it judges risky. Versions of these middleware were previously released in langchain-typesafe. They now require an explicit decision model through classifier=. (langchain#41766)
TypeSafe 0.1: TypeSafeClassifier implements the Decisions API and adds image inputs and Box answers. Its experimental middleware imports are deprecated: use langchain.agents.middleware with classifier=TypeSafeClassifier(). See the TypeSafe integration guide for usage and migration details.
Consistent refusal handling: OpenAI and Anthropic refusals use standard refusal content blocks. See Handle a model refusal.
Summarization improvements: SummarizationMiddleware accepts a separate model or custom callable through summarizer=.
Mid-conversation updates: Supported models accept Anthropic system and tool updates, OpenAI Responses tool additions, and OpenAI reasoning-effort changes without restarting the conversation.
Oct 22, 2026
langchain
langchain-core v1.7.0
In event streaming, tool-call arguments now stream as tool-call-delta events. Each event carries only the new part of the arguments, as text-delta does for text. Earlier versions sent block-delta events that repeated all of the arguments so far.
Upgrade clients before the server
Clients older than the versions below do not handle tool-call-delta. For example, earlier versions of @langchain/react can stop updating a useMessages view. The Agent Server passes events through unchanged, so the langchain-core version on the server decides which events clients receive.
Upgrade every client that reads the stream:
In JavaScript, upgrade @langchain/react, @langchain/vue, @langchain/svelte, or @langchain/angular to 1.2.6 or later.
In Python, upgrade langchain-core to 1.6.13 or later. langgraph-sdk uses it to read the stream.
Upgrade langchain-core on the server to 1.7.0 or later, together with langchain 1.4.7 or later.
langchain and deepagents accept any langchain-core 1.x, so upgrading either one can pull in 1.7.0. To hold the server back until you upgrade every client, pin langchain-core<1.7.0.
Breaking changes
Starting in langchain-core 1.6.13, iterating message.tool_calls yields only the new part of each tool call’s arguments, with the call’s id and name. Earlier versions yielded all of the arguments so far. A call’s chunks concatenate into its full arguments, and message.tool_calls.get() still returns the parsed tool calls.
Oct 14, 2026
langchain
langchain v1.4.6
HumanInTheLoopMiddleware can now pause once per tool call. Set interrupt_mode="per_call" and each gated call raises its own interrupt, which you answer by interrupt ID. Batched mode is still the default.
HumanInTheLoopMiddleware(interrupt_on={...}, interrupt_mode="per_call")
Features
Typed answers: each interrupt carries a response_schema listing the decisions that call allows, so a client can build its form from the schema. See Read the response schema.
Checked before saving: LangGraph rejects an invalid answer before it is saved, so you can correct it and answer the same interrupt again. See Correct an invalid answer.
Edits stay on the called tool: an edit can’t switch tools, and its arguments are checked against the tool’s own schema.
Use per-call mode for new agents. LangChain plans to make it the default in the next major release. See Pause once per tool call and the human-in-the-loop overview.
Sep 1, 2026
langchain
langchain v1.4.0
MCP support now ships inside LangChain in the langchain.mcp namespace, built on FastMCP. It replaces the standalone langchain-mcp-adapters package. Install it with the mcp extra:

pip

uv
pip install "langchain[mcp]"
The langchain.mcp namespace is in beta. Importing from it raises a LangChainBetaWarning.
Features
One adapter, any transport: MCPAdapter infers the transport from its target — a URL, a local script over stdio, an in-process server, an MCPConfig dict for multiple servers, or a pre-built fastmcp.Client. await adapter.list_tools() returns LangChain tools ready for create_agent. See the MCP overview.
Interrupt-driven elicitation: when a server asks for input mid-call, MCPAdapter surfaces the question as a LangGraph interrupt(), so a human answers and the run resumes. See Elicitation.
Authentication through FastMCP: bearer tokens, full OAuth 2.1 with dynamic client registration, or any httpx.Auth, including per-user authentication in a deployment. See Authentication.
Richer tool metadata: each tool carries its MCP provenance under an mcp namespace on its metadata, including annotations such as destructive_hint for gating destructive tools behind approval. See Tool metadata.