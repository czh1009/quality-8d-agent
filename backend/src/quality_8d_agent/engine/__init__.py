"""Engine modules for CAP-01, CAP-02, CAP-04, CAP-05, CAP-06, and report building."""

from .containment import build_d3_containment
from .planner import (
    InvestigationPlanner,
    PlannerOutcome,
    build_fallback_follow_up_checklist,
    generate_d5_to_7_plan,
    parse_d4_submission,
)
from .report_builder import (
    build_d5_to_7_markdown_section,
    build_d8_markdown_section,
    build_report_markdown,
)
from .state_machine import (
    ComplaintNotFoundError,
    InvalidStateTransitionError,
    InvestigationExecutionError,
    Quality8DStateMachine,
    RunNotFoundError,
)
from .verifier import DeterministicVerifier, verify_d4_submission

__all__ = [
    "ComplaintNotFoundError",
    "DeterministicVerifier",
    "InvalidStateTransitionError",
    "InvestigationExecutionError",
    "InvestigationPlanner",
    "PlannerOutcome",
    "Quality8DStateMachine",
    "RunNotFoundError",
    "build_d3_containment",
    "build_d5_to_7_markdown_section",
    "build_d8_markdown_section",
    "build_fallback_follow_up_checklist",
    "build_report_markdown",
    "generate_d5_to_7_plan",
    "parse_d4_submission",
    "verify_d4_submission",
]
