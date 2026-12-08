from pydantic import BaseModel


class AgentResult(BaseModel):
    agent: str
    status: str        # "pass" | "fail"
    reason: str = ""   # explanation — only required on fail


class Assumption(BaseModel):
    """A concrete technical choice introduced by a stage's outputs (e.g. 'Kafka
    for order events'), extracted by the stage judge and shared with later stages."""
    key: str
    value: str
    source_agent: str


class JudgeVerdict(BaseModel):
    verdict: str                  # "pass" | "fail"
    results: list[AgentResult]
    new_assumptions: list[Assumption] = []
