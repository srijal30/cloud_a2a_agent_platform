"""Our own LLM types. Provider adapters convert to and from these; nothing provider-specific leaks out."""

from dataclasses import dataclass, field
from typing import Literal, Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class ToolResult:
    id: str
    name: str
    content: str
    is_error: bool = False


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict  # JSON Schema for the tool's arguments


@dataclass
class Message:
    role: Literal["user", "model", "tool"]
    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_result: ToolResult | None = None
    raw: dict | None = None  # provider's original reply, replayed as-is


@dataclass
class LLMReply:
    text: str | None
    tool_calls: list[ToolCall]
    raw: dict | None


class LLM(Protocol):
    async def chat(self, system: str, messages: list[Message], tools: list[ToolSpec]) -> LLMReply: ...
