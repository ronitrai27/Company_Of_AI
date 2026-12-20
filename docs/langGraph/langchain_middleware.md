# Middleware

> langchain → Middleware

!!! note "Reference docs"

    This page contains **reference documentation** for Middleware. See [the docs](https://docs.langchain.com/oss/python/langchain/middleware) for conceptual guides, tutorials, and examples on using Middleware.

## Middleware classes

LangChain provides prebuilt middleware for common agent use cases:

| CLASS                                                                                           | DESCRIPTION                                                                |
| ----------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| [`SummarizationMiddleware`](#langchain.agents.middleware.SummarizationMiddleware)               | Automatically summarize conversation history when approaching token limits |
| [`HumanInTheLoopMiddleware`](#langchain.agents.middleware.HumanInTheLoopMiddleware)             | Pause execution for human approval of tool calls                           |
| [`ModelCallLimitMiddleware`](#langchain.agents.middleware.ModelCallLimitMiddleware)             | Limit the number of model calls to prevent excessive costs                 |
| [`ToolCallLimitMiddleware`](#langchain.agents.middleware.ToolCallLimitMiddleware)               | Control tool execution by limiting call counts                             |
| [`ModelFallbackMiddleware`](#langchain.agents.middleware.ModelFallbackMiddleware)               | Automatically fallback to alternative models when primary fails            |
| [`PIIMiddleware`](#langchain.agents.middleware.PIIMiddleware)                                   | Detect and handle Personally Identifiable Information                      |
| [`TodoListMiddleware`](#langchain.agents.middleware.TodoListMiddleware)                         | Equip agents with task planning and tracking capabilities                  |
| [`LLMToolSelectorMiddleware`](#langchain.agents.middleware.LLMToolSelectorMiddleware)           | Use an LLM to select relevant tools before calling main model              |
| [`ToolRetryMiddleware`](#langchain.agents.middleware.ToolRetryMiddleware)                       | Automatically retry failed tool calls with exponential backoff             |
| [`LLMToolEmulator`](#langchain.agents.middleware.LLMToolEmulator)                               | Emulate tool execution using LLM for testing purposes                      |
| [`ContextEditingMiddleware`](#langchain.agents.middleware.ContextEditingMiddleware)             | Manage conversation context by trimming or clearing tool uses              |
| [`ShellToolMiddleware`](#langchain.agents.middleware.ShellToolMiddleware)                       | Expose a persistent shell session to agents for command execution          |
| [`FilesystemFileSearchMiddleware`](#langchain.agents.middleware.FilesystemFileSearchMiddleware) | Provide Glob and Grep search tools over filesystem files                   |
| [`AgentMiddleware`](#langchain.agents.middleware.AgentMiddleware)                               | Base middleware class for creating custom middleware                       |

## Decorators

Create custom middleware using these decorators:

| DECORATOR                                                          | DESCRIPTION                                              |
| ------------------------------------------------------------------ | -------------------------------------------------------- |
| [`@before_agent`](#langchain.agents.middleware.before_agent)       | Execute logic before agent execution starts              |
| [`@before_model`](#langchain.agents.middleware.before_model)       | Execute logic before each model call                     |
| [`@after_model`](#langchain.agents.middleware.after_model)         | Execute logic after each model receives a response       |
| [`@after_agent`](#langchain.agents.middleware.after_agent)         | Execute logic after agent execution completes            |
| [`@wrap_model_call`](#langchain.agents.middleware.wrap_model_call) | Wrap and intercept model calls                           |
| [`@wrap_tool_call`](#langchain.agents.middleware.wrap_tool_call)   | Wrap and intercept tool calls                            |
| [`@dynamic_prompt`](#langchain.agents.middleware.dynamic_prompt)   | Generate dynamic system prompts based on request context |
| [`@hook_config`](#langchain.agents.middleware.hook_config)         | Configure hook behavior (e.g., conditional routing)      |

## Types and utilities

Core types for building middleware:

| TYPE                                                                  | DESCRIPTION                                          |
| --------------------------------------------------------------------- | ---------------------------------------------------- |
| [`AgentState`](#langchain.agents.middleware.AgentState)               | State container for agent execution                  |
| [`ModelRequest`](#langchain.agents.middleware.ModelRequest)           | Request details passed to model calls                |
| [`ModelResponse`](#langchain.agents.middleware.ModelResponse)         | Response details from model calls                    |
| [`ClearToolUsesEdit`](#langchain.agents.middleware.ClearToolUsesEdit) | Utility for clearing tool usage history from context |
| [`InterruptOnConfig`](#langchain.agents.middleware.InterruptOnConfig) | Configuration for human-in-the-loop interruptions    |

[`SummarizationMiddleware`](#langchain.agents.middleware.SummarizationMiddleware) types:

| TYPE                                                                            | DESCRIPTION                            |
| ------------------------------------------------------------------------------- | -------------------------------------- |
| [`ContextSize`](#langchain.agents.middleware.summarization.ContextSize)         | Union type                             |
| [`ContextFraction`](#langchain.agents.middleware.summarization.ContextFraction) | Summarize at fraction of total context |
| [`ContextTokens`](#langchain.agents.middleware.summarization.ContextTokens)     | Summarize at token threshold           |
| [`ContextMessages`](#langchain.agents.middleware.summarization.ContextMessages) | Summarize at message threshold         |

<!-- TODO: `ignore_init_summary` doesn't seem to work.  -->

## Classes

- [`SummarizationMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/summarization/SummarizationMiddleware)
- [`HumanInTheLoopMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/human_in_the_loop/HumanInTheLoopMiddleware)
- [`ModelCallLimitMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/model_call_limit/ModelCallLimitMiddleware)
- [`ToolCallLimitMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/tool_call_limit/ToolCallLimitMiddleware)
- [`ModelFallbackMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/model_fallback/ModelFallbackMiddleware)
- [`PIIMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/pii/PIIMiddleware)
- [`TodoListMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/todo/TodoListMiddleware)
- [`LLMToolSelectorMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/tool_selection/LLMToolSelectorMiddleware)
- [`ToolRetryMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/tool_retry/ToolRetryMiddleware)
- [`LLMToolEmulator`](https://reference.langchain.com/python/langchain/agents/middleware/tool_emulator/LLMToolEmulator)
- [`ContextEditingMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/context_editing/ContextEditingMiddleware)
- [`ShellToolMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/shell_tool/ShellToolMiddleware)
- [`FilesystemFileSearchMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/file_search/FilesystemFileSearchMiddleware)
- [`AgentMiddleware`](https://reference.langchain.com/python/langchain/agents/middleware/types/AgentMiddleware)
- [`AgentState`](https://reference.langchain.com/python/langchain/agents/middleware/types/AgentState)
- [`ModelRequest`](https://reference.langchain.com/python/langchain/agents/middleware/types/ModelRequest)
- [`ModelResponse`](https://reference.langchain.com/python/langchain/agents/middleware/types/ModelResponse)
- [`ClearToolUsesEdit`](https://reference.langchain.com/python/langchain/agents/middleware/context_editing/ClearToolUsesEdit)
- [`InterruptOnConfig`](https://reference.langchain.com/python/langchain/agents/middleware/human_in_the_loop/InterruptOnConfig)

## Functions

- [`before_agent()`](https://reference.langchain.com/python/langchain/agents/middleware/types/before_agent)
- [`before_model()`](https://reference.langchain.com/python/langchain/agents/middleware/types/before_model)
- [`after_model()`](https://reference.langchain.com/python/langchain/agents/middleware/types/after_model)
- [`after_agent()`](https://reference.langchain.com/python/langchain/agents/middleware/types/after_agent)
- [`wrap_model_call()`](https://reference.langchain.com/python/langchain/agents/middleware/types/wrap_model_call)
- [`wrap_tool_call()`](https://reference.langchain.com/python/langchain/agents/middleware/types/wrap_tool_call)
- [`dynamic_prompt()`](https://reference.langchain.com/python/langchain/agents/middleware/types/dynamic_prompt)
- [`hook_config()`](https://reference.langchain.com/python/langchain/agents/middleware/types/hook_config)

## Types

- [`ContextSize`](https://reference.langchain.com/python/langchain/agents/middleware/summarization/ContextSize)

## Constants

- [`ContextFraction`](https://reference.langchain.com/python/langchain/agents/middleware/summarization/ContextFraction)
- [`ContextTokens`](https://reference.langchain.com/python/langchain/agents/middleware/summarization/ContextTokens)
- [`ContextMessages`](https://reference.langchain.com/python/langchain/agents/middleware/summarization/ContextMessages)



Context compaction in LangGraph agents
Add SummarizationMiddleware to your agent. When token limits are approached, it summarizes older messages while preserving recent ones:

from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware

agent = create_agent(
    model="gpt-6.1-sol",
    tools=[your_weather_tool, your_calculator_tool],
    middleware=[
        SummarizationMiddleware(
            model="gpt-5.4-mini",      # cheaper model for summaries
            trigger=("tokens", 4000),  # when to summarize
            keep=("messages", 20),     # recent messages to preserve
        ),
    ],
)

Copy
If you use Deep Agents, compaction is built in — every create_deep_agent call already includes SummarizationMiddleware (triggers at 85% of max_input_tokens, keeps 10% as recent context) plus automatic offloading of large tool outputs to the filesystem (context engineering docs). You can also give the agent an on-demand compact_conversation tool via create_summarization_tool_middleware (on-demand compaction).