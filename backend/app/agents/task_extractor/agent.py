"""The task extractor LlmAgent, configured from info.yml."""

from pathlib import Path

import yaml
from google.adk.agents import LlmAgent

from app.agents.task_extractor.schemas import TaskList
from app.core.llm import build_model

_info: dict = yaml.safe_load(
    (Path(__file__).parent / "info.yml").read_text(encoding="utf-8")
)

task_extractor_agent = LlmAgent(
    name=_info["name"],
    model=build_model(),
    description=_info["description"],
    instruction=_info["instruction"],
    output_schema=TaskList,
)
