"""
Router - filters which agents in the current stage need to rerun after a
stage judge conflict verdict.
"""
from app.judge.schemas import JudgeVerdict


def failed_agents(verdict: JudgeVerdict, all_agents: list[str]) -> list[str]:
    """Return names from all_agents that the judge marked as failed."""
    candidates = set(all_agents)
    return [r.agent for r in verdict.results if r.status == "fail" and r.agent in candidates]
