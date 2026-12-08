from pydantic import BaseModel, Field


class AgentRunRequest(BaseModel):
    agent_name: str = Field(default="velora", description="Name of the registered agent to invoke")
    message: str = Field(..., description="User message to send to the agent")
    session_id: str | None = Field(default=None, description="Reuse an existing session; omit to start a new one")


class AgentRunResponse(BaseModel):
    session_id: str
    agent_name: str
    reply: str
