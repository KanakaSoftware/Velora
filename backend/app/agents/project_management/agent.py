from pathlib import Path

import yaml
from google.adk.agents import LlmAgent

from app.core.llm import build_model
from app.tools.common import get_current_date

_info: dict = yaml.safe_load(
    (Path(__file__).parent / "info.yml").read_text(encoding="utf-8")
)

project_management_agent = LlmAgent(
    name=_info["name"],
    model=build_model(),
    description=_info["description"],
    instruction=_info["instruction"],
    tools=[get_current_date],
    output_key=_info["output_key"],
)
