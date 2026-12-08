"""
hitl.py — Human-in-the-Loop node for dynamic workflows.

GetInput is a BaseNode that pauses the workflow and asks the human a question.
The workflow stays paused until the API caller sends the answer via /resume.

How it works:
  1. The orchestrator workflow calls ctx.run_node(GetInput(...))
  2. GetInput yields a RequestInput — ADK saves session state and pauses
  3. The /run endpoint detects the pause and returns the question to the frontend
  4. The user answers; frontend POSTs to /resume with session_id + answer
  5. ADK resumes the workflow — GetInput returns the user's answer as its output
  6. The workflow continues to the next question or to dispatch
"""
from typing import Any, AsyncGenerator

from pydantic import PrivateAttr

from google.adk.events import RequestInput
from google.adk.workflow import BaseNode


class GetInput(BaseNode):
    """
    Pauses the dynamic workflow and surfaces a question to the human user.

    rerun_on_resume: bool = False tells ADK: when resuming this node, do NOT
    re-execute _run_impl() — instead, yield the stored user answer as the output.
    This is what makes the answer flow back into ctx.run_node(...) as the return value.
    """

    rerun_on_resume: bool = False

    _question: str = PrivateAttr()

    def __init__(self, question: str, name: str):
        super().__init__(name=name)
        self._question = question

    async def _run_impl(self, *, ctx: Any, node_input: Any = None) -> AsyncGenerator[Any, None]:
        # Yielding RequestInput tells ADK to pause here and wait for human input.
        # The message is what gets surfaced to the caller as the question to show the user.
        yield RequestInput(message=self._question)
