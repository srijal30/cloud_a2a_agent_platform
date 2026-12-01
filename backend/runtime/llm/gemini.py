"""Gemini adapter. The only file that imports google-genai.

Two ways to reach Gemini, same code otherwise:
- Vertex AI (cloud): vertexai=True with project and location, authenticated as the runtime's service account. No key.
- Gemini API key (local default): the AI Studio endpoint with GEMINI_API_KEY.
"""

import asyncio
import json
import random
import uuid

from google import genai
from google.genai import errors, types

from backend.runtime.llm.base import LLMReply, Message, ToolCall, ToolSpec

# JSON Schema keys Gemini accepts. Everything else ($schema, additionalProperties, ...) is dropped.
_SCHEMA_KEYS = {"type", "description", "properties", "required", "items", "enum", "format",
                "nullable", "anyOf", "minimum", "maximum", "minItems", "maxItems", "title"}


def clean_schema(schema: dict) -> dict:
    out = {}
    for key, value in schema.items():
        if key not in _SCHEMA_KEYS:
            continue
        if key == "properties":
            value = {name: clean_schema(sub) for name, sub in value.items()}
        elif key == "items":
            value = clean_schema(value)
        elif key == "anyOf":
            value = [clean_schema(sub) for sub in value]
        elif key == "type" and isinstance(value, list):  # ["string", "null"] -> string, nullable
            if "null" in value:
                out["nullable"] = True
            value = next((t for t in value if t != "null"), "string")
        out[key] = value
    return out


def _to_contents(messages: list[Message]) -> list[types.Content]:
    contents: list[types.Content] = []
    for msg in messages:
        if msg.role == "user":
            contents.append(types.Content(role="user", parts=[types.Part(text=msg.text or "")]))
        elif msg.role == "model":
            if msg.raw is not None:
                contents.append(types.Content.model_validate_json(json.dumps(msg.raw)))
            else:
                parts = [types.Part(text=msg.text)] if msg.text else []
                parts += [types.Part(function_call=types.FunctionCall(id=c.id, name=c.name, args=c.args))
                          for c in msg.tool_calls]
                contents.append(types.Content(role="model", parts=parts))
        elif msg.role == "tool":
            r = msg.tool_result
            part = types.Part(function_response=types.FunctionResponse(
                id=r.id, name=r.name,
                response={"error": r.content} if r.is_error else {"output": r.content}))
            # Responses to one model turn's calls go together in a single user turn.
            prev = contents[-1] if contents else None
            if prev and prev.role == "user" and prev.parts and prev.parts[0].function_response:
                prev.parts.append(part)
            else:
                contents.append(types.Content(role="user", parts=[part]))
    return contents


RETRY_STATUS = {429, 500, 503}  # rate limited, or a temporary server problem
RETRY_DELAYS_S = (2, 4, 8)


class GeminiLLM:
    def __init__(self, model: str, api_key: str = "", vertex_project: str = "", vertex_location: str = "global"):
        if vertex_project:
            self._client = genai.Client(vertexai=True, project=vertex_project, location=vertex_location)
        else:
            self._client = genai.Client(api_key=api_key)
        self._model = model

    async def _generate(self, contents, config):
        """generate_content, retrying rate limits and temporary errors with backoff before giving up."""
        for delay in (*RETRY_DELAYS_S, None):
            try:
                return await self._client.aio.models.generate_content(model=self._model, contents=contents, config=config)
            except errors.APIError as e:
                if delay is None or e.code not in RETRY_STATUS:
                    raise
                await asyncio.sleep(delay + random.uniform(0, 1))

    async def chat(self, system: str, messages: list[Message], tools: list[ToolSpec]) -> LLMReply:
        decls = [types.FunctionDeclaration(name=t.name, description=t.description,
                                           parameters=clean_schema(t.input_schema) or None)
                 for t in tools]
        config = types.GenerateContentConfig(
            system_instruction=system,
            tools=[types.Tool(function_declarations=decls)] if decls else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        resp = await self._generate(_to_contents(messages), config)

        if not resp.candidates or resp.candidates[0].content is None:
            reason = resp.candidates[0].finish_reason if resp.candidates else resp.prompt_feedback
            raise RuntimeError(f"Gemini returned no content: {reason}")
        content = resp.candidates[0].content
        parts = content.parts or []

        text = "".join(p.text for p in parts if p.text and not p.thought) or None
        calls = [ToolCall(id=p.function_call.id or uuid.uuid4().hex,
                          name=p.function_call.name, args=dict(p.function_call.args or {}))
                 for p in parts if p.function_call]
        raw = json.loads(content.model_dump_json(exclude_none=True))
        return LLMReply(text=text, tool_calls=calls, raw=raw)
