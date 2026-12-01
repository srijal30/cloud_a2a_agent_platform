"""API models for the agents area. Agent Card fields follow A2A 1.0.0."""

from datetime import datetime

from pydantic import BaseModel, Field

ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"
# mcp:<tool_name> or a2a:<target_agent_id>:<skill_id>
PERMISSION_KEY_PATTERN = r"^(mcp:[a-z0-9_]{1,64}|a2a:[A-Za-z0-9_-]{1,64}:[A-Za-z0-9_-]{1,64})$"

# --- Agents ---


class SkillIn(BaseModel):
    id: str = Field(pattern=ID_PATTERN)
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)
    tags: list[str] = Field(default_factory=list, max_length=20)


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)
    instructions: str = Field(min_length=1, max_length=20_000, description="The agent's system prompt.")
    model: str | None = Field(default=None, max_length=100, description="null = the server's default model.")
    skills: list[SkillIn] = Field(default_factory=list, max_length=20)


class AgentUpdate(BaseModel):
    """Only the fields present are changed."""
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    instructions: str | None = Field(default=None, min_length=1, max_length=20_000)
    model: str | None = Field(default=None, max_length=100)
    skills: list[SkillIn] | None = Field(default=None, max_length=20)


class AgentOut(BaseModel):
    id: str
    name: str
    description: str
    instructions: str
    model: str | None
    skills: list[SkillIn]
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
    permission_key: str | None = Field(
        description="mcp:<name>, or null for send_to_agent, whose keys are a2a:<agent_id>:<skill_id>.")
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
