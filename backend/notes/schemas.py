"""API models for the notes area."""

from datetime import datetime

from pydantic import BaseModel, Field

from db.notes import MAX_TEXT, NAME_PATTERN


class NoteCreate(BaseModel):
    name: str = Field(pattern=NAME_PATTERN, description="1-64 lowercase letters, digits or '-'. Fixed once created.")
    text: str = Field(default="", max_length=MAX_TEXT)


class NoteUpdate(BaseModel):
    text: str = Field(max_length=MAX_TEXT)


class NoteOut(BaseModel):
    name: str
    text: str
    created_at: datetime
    updated_at: datetime
    updated_by: str = Field(description='"user", or "agent:<agent_id>" for the agent that last changed it.')
