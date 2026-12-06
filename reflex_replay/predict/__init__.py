"""Predictive execution (docs/DESIGN_PREDICTIVE.md): the model plans several steps with expected states,
the executor checks them locally and calls the model again only on a surprise.

  plan.py      reply -> validated skill-format steps (Segment)
  planner.py   prompts + model call -> Segment
  executor.py  run_segment (local, no model) / run_task (the loop)
  escalate.py  what happens on a mismatch (one extra wait, replan with the failure, screenshot rule)
"""

from .executor import TaskResult, run_segment, run_task
from .plan import PlanError, Segment

__all__ = ["PlanError", "Segment", "TaskResult", "run_segment", "run_task"]
