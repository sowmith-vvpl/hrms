"""
Interview flow permissions.

HR logs a walk-in and allocates the next round to a specific person. That person interviews the
candidate on the same evaluation sheet and then sends the candidate to the final HR discussion,
allocates one more round to someone else, or rejects. HR's final discussion decides Selected or
Rejected. Only people with "view_all" and the person currently allocated can see a candidate.

    view_all        see every candidate (HR / admin); without it a user sees only candidates
                    currently allocated to them
    allocate        choose who takes the next interview round
    take_interview  can be chosen as an interviewer
    hr_final        run the final HR discussion and mark the candidate Selected or Rejected

They live in the same role matrix as every other permission, under their own module key, so they
are managed from Roles & Permissions.
"""

from typing import Dict

ROUNDS_MODULE = "interviewRounds"

ROUND_ACTIONS = ("view_all", "allocate", "take_interview", "hr_final")

# Keys from the first version of this module, removed by migrate_interview_flow.py
LEGACY_ROUND_ACTIONS = ("hr_round", "department_round", "head_round")


def round_permissions(value: bool = False) -> Dict[str, bool]:
    """A fresh permission block for the rounds module, every action set to `value`."""
    return {action: value for action in ROUND_ACTIONS}
