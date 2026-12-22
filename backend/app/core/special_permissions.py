"""
Permissions that are not plain view/create/edit/delete.

They live in the same role matrix as every other permission, each under its own module key, and
are switched on and off from Roles & Permissions.

    interviewRounds   see_all / allocate / take_interview / hr_final  (the hiring flow)
    employeeDirectory view_ctc, generate_letters,                      (who may see and set salary;
                      manage_exit, exit_interview                       who may print internship /
                                                                        offer letters; who may record
                                                                        a resignation and its last
                                                                        working day; who may run and
                                                                        read the exit interview)
    businessUnit      operations / tech                                 (Ops vs Tech universe access)
    annualAppraisal   view / fill / review / manage                     (yearly appraisal)
    probation         view / fill / review / manage                     (probation & onboarding)
"""

from typing import Dict, Tuple

from app.core.interview_rounds import ROUND_ACTIONS, ROUNDS_MODULE

EMPLOYEE_DIRECTORY_MODULE = "employeeDirectory"
EMPLOYEE_DIRECTORY_ACTIONS = ("view_ctc", "generate_letters", "manage_exit", "exit_interview")

BUSINESS_UNIT_MODULE = "businessUnit"
BUSINESS_UNIT_ACTIONS = ("operations", "tech")

ANNUAL_APPRAISAL_MODULE = "annualAppraisal"
ANNUAL_APPRAISAL_ACTIONS = ("view", "fill", "review", "manage")

PROBATION_MODULE = "probation"
PROBATION_ACTIONS = ("view", "fill", "review", "manage")

SPECIAL_PERMISSION_GROUPS: Dict[str, Tuple[str, ...]] = {
    ROUNDS_MODULE: ROUND_ACTIONS,
    EMPLOYEE_DIRECTORY_MODULE: EMPLOYEE_DIRECTORY_ACTIONS,
    BUSINESS_UNIT_MODULE: BUSINESS_UNIT_ACTIONS,
    ANNUAL_APPRAISAL_MODULE: ANNUAL_APPRAISAL_ACTIONS,
    PROBATION_MODULE: PROBATION_ACTIONS,
}


def special_permissions(module: str, value: bool = False) -> Dict[str, bool]:
    """A fresh permission block for a special module, every action set to `value`."""
    return {action: value for action in SPECIAL_PERMISSION_GROUPS[module]}
