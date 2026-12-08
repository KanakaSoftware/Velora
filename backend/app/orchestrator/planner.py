"""
Agent Registry — the single place where all sub-agents are registered.

Every agent is a leaf LlmAgent. The orchestrator (via requirements_builder)
decides which ones to run and in what order — no execution pattern is hardcoded here.

To add a new agent: import it and add it to AGENT_REGISTRY, AGENT_OUTPUT_MAP and AGENT_FILENAMES.
"""
import re

from google.adk.agents import BaseAgent

from app.agents.hld.agent import hld_agent
from app.agents.lld.agent import lld_agent
from app.agents.design_patterns.agent import design_patterns_agent
from app.agents.infra.agent import infra_agent
from app.agents.project_management.agent import project_management_agent
from app.agents.specification.agent import specification_agent
from app.agents.backend_testing.agent import backend_testing_agent
from app.agents.frontend_testing.agent import frontend_testing_agent
from app.agents.e2e_testing.agent import e2e_testing_agent
from app.agents.ui_design.agent import ui_design_agent

AGENT_REGISTRY: dict[str, BaseAgent] = {
    "hld":                hld_agent,
    "lld":                lld_agent,
    "design_patterns":    design_patterns_agent,
    "infra":              infra_agent,
    "project_management": project_management_agent,
    "specification":      specification_agent,
    "backend_testing":    backend_testing_agent,
    "frontend_testing":   frontend_testing_agent,
    "e2e_testing":        e2e_testing_agent,
    "ui_design":          ui_design_agent,
}

# Maps each registry agent name -> (display_name, session_state_key).
AGENT_OUTPUT_MAP: dict[str, tuple[str, str]] = {
    "hld":                ("hld",                "hld_output"),
    "lld":                ("lld",                "lld_output"),
    "design_patterns":    ("design_patterns",    "design_patterns_output"),
    "infra":              ("infra",              "infra_plan"),
    "project_management": ("project_management", "pm_plan"),
    "specification":      ("specification",      "specification_output"),
    "backend_testing":    ("backend_testing",    "backend_testing_plan"),
    "frontend_testing":   ("frontend_testing",   "frontend_testing_plan"),
    "e2e_testing":        ("e2e_testing",        "e2e_testing_plan"),
    "ui_design":          ("ui_design",          "ui_design_plan"),
}

_OUTPUT_AGENT = {key: name for name, (_, key) in AGENT_OUTPUT_MAP.items()}

# Maps each registry agent name -> document file name under documents/v{n}/.
AGENT_FILENAMES: dict[str, str] = {
    "hld":                "hld.md",
    "lld":                "lld.md",
    "design_patterns":    "design_patterns.md",
    "infra":              "infra.md",
    "project_management": "pm.md",
    "specification":      "specification.md",
    "backend_testing":    "backend_testing.md",
    "frontend_testing":   "frontend_testing.md",
    "e2e_testing":        "e2e_testing.md",
    "ui_design":          "ui_design.md",
}


def resolve_agents(agent_names: list[str]) -> list[BaseAgent]:
    """Return agent instances for a list of names. Skips unknown names."""
    return [AGENT_REGISTRY[name] for name in agent_names if name in AGENT_REGISTRY]


def upstream_agents(name: str) -> list[str]:
    """Agents whose documents `name` reads, taken from the {key?} placeholders in its
    instruction, so the judge gets exactly what the agent got."""
    keys = re.findall(r"\{(\w+)\??\}", AGENT_REGISTRY[name].instruction)
    return list(dict.fromkeys(_OUTPUT_AGENT[k] for k in keys if k in _OUTPUT_AGENT))
