from pathlib import Path

import yaml
from google.adk.agents import LlmAgent

from app.core.config import settings
from app.core.llm import build_model
from app.judge.schemas import JudgeVerdict

_prompt = yaml.safe_load((Path(__file__).parent / "prompt.yaml").read_text())

judge_agent = LlmAgent(
    name=_prompt["name"],
    model=build_model(),
    description=_prompt["description"],
    instruction=_prompt["system_prompt"],
    output_schema=JudgeVerdict,  # ADK parses LLM output into this Pydantic model
    tools=[],
)
