"""API models for the agents area. Agent Card fields follow A2A 1.0.0."""

from datetime import datetime

from pydantic import BaseModel, Field

# mcp:<tool_name>, a2a:<agent_id>, note:<note_name>:read, note:<note_name>:write
PERMISSION_KEY_PATTERN = (r"^(mcp:[a-z0-9_]{1,64}|a2a:[A-Za-z0-9_-]{1,64}"
                          r"|note:[a-z0-9][a-z0-9-]{0,63}:(read|write))$")

# --- Agents ---


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=1000,
                             description="What the agent does. Other agents read this to decide whether to call it.")
    instructions: str = Field(min_length=1, max_length=20_000, description="The agent's system prompt.")
    model: str | None = Field(default=None, max_length=100, description="null = the server's default model.")


class AgentUpdate(BaseModel):
    """Only the fields present are changed."""
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, min_length=1, max_length=1000)
    instructions: str | None = Field(default=None, min_length=1, max_length=20_000)
    model: str | None = Field(default=None, max_length=100)


class AgentOut(BaseModel):
    id: str
    name: str
    description: str
    instructions: str
    model: str | None
    created_at: datetime
    updated_at: datetime


# --- Permissions ---


class PermissionsOut(BaseModel):
    agent_id: str
    grants: dict[str, bool] = Field(description="Permission key -> allowed. A missing key means denied.")
    updated_by: str | None
    updated_at: datetime | None


class PermissionsReplace(BaseModel):
    grants: dict[str, bool]


class GrantSet(BaseModel):
    key: str = Field(pattern=PERMISSION_KEY_PATTERN)
    value: bool


# --- Tools ---


class ToolOut(BaseModel):
    name: str
    description: str
    permission_key: str = Field(description="mcp:<name>. Notes tools and call_agent also need a per-note or "
                                            "per-agent key (note:<name>:read|write, a2a:<agent_id>).")
    input_schema: dict


# --- A2A Agent Card ---


class AgentInterface(BaseModel):
    url: str
    protocolBinding: str
    protocolVersion: str


class AgentCardSkill(BaseModel):
    id: str
    name: str
    description: str
    tags: list[str] = Field(default_factory=list)


class AgentCapabilities(BaseModel):
    streaming: bool = False
    pushNotifications: bool = False


class AgentCard(BaseModel):
    name: str
    description: str
    supportedInterfaces: list[AgentInterface]
    version: str
    capabilities: AgentCapabilities = Field(default_factory=AgentCapabilities)
    defaultInputModes: list[str] = Field(default_factory=lambda: ["text/plain"])
    defaultOutputModes: list[str] = Field(default_factory=lambda: ["text/plain"])
    skills: list[AgentCardSkill]
