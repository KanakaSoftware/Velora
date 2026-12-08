from pathlib import Path

import yaml
from google.adk.agents import LlmAgent

from app.core.llm import build_model
from app.tools.common import get_current_date
from app.tools.testing import (
    calculate_test_coverage,
    categorize_test_cases,
    estimate_test_effort,
    generate_test_matrix,
)

_info: dict = yaml.safe_load(
    (Path(__file__).parent / "info.yml").read_text(encoding="utf-8")
)

e2e_testing_agent = LlmAgent(
    name=_info["name"],
    model=build_model(),
    description=_info["description"],
    instruction=_info["instruction"],
    tools=[
        get_current_date,
        categorize_test_cases,
        calculate_test_coverage,
        estimate_test_effort,
        generate_test_matrix,
    ],
    output_key=_info["output_key"],
)
