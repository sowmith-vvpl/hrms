"""
The Exit Interview form: what it asks, what is accepted, and how answers are shaped.

This mirrors the company's printed form (VVL Exit Interview). The screens read the questions, the
reason lists and the limits from here (GET /exit-interviews/form), so nothing about the form is
written twice.

Answers are stored in two parts, because two different people fill them in:

  employee  reason, employee_comments, answers{q1..q6}, rating, issues{...}, issues_other_text
  hr        reason (HR may correct it), hr_comments, eligible_for_rehire

Every text goes through the same cleaning: control characters removed, blank lines limited, length
capped, and every character checked against the printing font.
"""

import copy
import re
import unicodedata
from typing import Any, Dict, Optional

from app.exit_interview import fonts as form_fonts

FORM_VERSION = 1
TITLE = "Exit Interview"

# (key, label) - exactly the tick boxes of the printed form
REASON_GROUPS = (
    {
        "key": "voluntary",
        "label": "Voluntary",
        "reasons": (
            ("career_growth", "Career Growth"),
            ("personal_reasons", "Personal Reasons"),
            ("relocation", "Relocation"),
            ("dissatisfaction", "Dissatisfaction"),
            ("compensation", "Compensation"),
            ("health_reasons", "Health Reasons"),
            ("other", "Other"),
        ),
    },
    {
        "key": "involuntary",
        "label": "Involuntary",
        "reasons": (
            ("attendance", "Attendance"),
            ("policy_violation", "Violation of Company Policy"),
            ("lay_off", "Lay Off"),
            ("restructuring", "Restructuring"),
            ("position_eliminated", "Position Eliminated"),
            ("termination", "Termination"),
            ("other", "Other"),
        ),
    },
)
OTHER_REASON = "other"

QUESTIONS = (
    ("q1", "What did you find most satisfying about your job?"),
    ("q2", "What did you find most frustrating about your job?"),
    ("q3", "Were there any company policies or procedures that made your work more difficult?"),
    ("q4", "Would you consider returning to this company in the future?"),
    ("q5", "Would you recommend this company to a friend as a good place to work?"),
    ("q6", "Is there anything the company could have done to prevent you from leaving?"),
)

# (key, label). The last one is "Other ____" with a line to write what it is.
ISSUES = (
    ("remuneration", "Remuneration"),
    ("type_of_work", "Type of Work"),
    ("responsibility", "Level of Responsibility"),
    ("feedback", "Feedback"),
    ("changing_job", "Changing Nature of the Job"),
    ("manager_support", "Support from Manager"),
    ("peer_support", "Support from Peers"),
    ("work_pressure", "Work Pressure"),
    ("communication", "Overall Communication with Manager & Peers"),
    ("other", "Other"),
)
ISSUE_IMPACTS = ("negative", "positive")

RATING_MIN, RATING_MAX = 1, 5
REHIRE_CHOICES = ("yes", "no")

LIMITS = {
    "comments": 1200,   # employee comments, HR comments
    "answer": 800,      # each of the six questions
    "other": 60,        # the text next to an "Other"
}

_QUESTION_KEYS = {k for k, _ in QUESTIONS}
_ISSUE_KEYS = {k for k, _ in ISSUES}
_REASONS = {g["key"]: {k for k, _ in g["reasons"]} for g in REASON_GROUPS}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b-\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]")
_EMPLOYEE_KEYS = {"reason", "employee_comments", "answers", "rating", "issues", "issues_other_text"}
_HR_KEYS = {"reason", "hr_comments", "eligible_for_rehire"}


class ExitFormError(ValueError):
    """What was typed cannot be used. The message is safe to show on screen."""


# ---------------------------------------------------------------- shapes

def empty_reason() -> Dict[str, Any]:
    return {"group": None, "key": None, "other_text": ""}


def empty_employee() -> Dict[str, Any]:
    return {
        "reason": empty_reason(),
        "employee_comments": "",
        "answers": {key: "" for key, _ in QUESTIONS},
        "rating": None,
        "issues": {key: None for key, _ in ISSUES},
        "issues_other_text": "",
    }


def empty_hr() -> Dict[str, Any]:
    return {"reason": empty_reason(), "hr_comments": "", "eligible_for_rehire": None}


def describe() -> Dict[str, Any]:
    """Everything a screen needs to draw the form."""
    return {
        "version": FORM_VERSION,
        "title": TITLE,
        "reason_groups": [
            {"key": g["key"], "label": g["label"], "reasons": [{"key": k, "label": label} for k, label in g["reasons"]]}
            for g in REASON_GROUPS
        ],
        "other_reason": OTHER_REASON,
        "questions": [{"key": k, "label": label} for k, label in QUESTIONS],
        "issues": [{"key": k, "label": label, "other": k == "other"} for k, label in ISSUES],
        "impacts": list(ISSUE_IMPACTS),
        "rating": {"min": RATING_MIN, "max": RATING_MAX},
        "limits": dict(LIMITS),
        "font": form_fonts.font_status(),
    }


# ---------------------------------------------------------------- cleaning

def _text(value: Any, label: str, max_len: int, *, multiline: bool) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ExitFormError(f"{label} must be text")
    text = unicodedata.normalize("NFC", value).replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    text = _CONTROL.sub("", text)
    if not multiline:
        text = " ".join(text.split())
    else:
        lines = [" ".join(line.split()) for line in text.split("\n")]
        text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip("\n")
    text = text.strip()
    if len(text) > max_len:
        raise ExitFormError(f"{label} is too long (at most {max_len} characters)")
    bad = form_fonts.unsupported_characters(text)
    if bad:
        shown = " ".join(bad[:5])
        raise ExitFormError(f"{label} has a character the printed form cannot show ({shown}). Please use English letters and numbers")
    return text


def _clean_reason(raw: Any, *, label: str = "The reason for separation") -> Dict[str, Any]:
    if raw is None:
        return empty_reason()
    if not isinstance(raw, dict) or set(raw) - {"group", "key", "other_text"}:
        raise ExitFormError(f"{label} is not valid")
    group, key = raw.get("group"), raw.get("key")
    if group in (None, "") and key in (None, ""):
        return empty_reason()
    if group not in _REASONS or key not in _REASONS[group]:
        raise ExitFormError(f"Choose one of the listed reasons for separation")
    other_text = _text(raw.get("other_text"), "The text next to Other", LIMITS["other"], multiline=False)
    if key != OTHER_REASON:
        other_text = ""
    return {"group": group, "key": key, "other_text": other_text}


def _require_reason(reason: Dict[str, Any]) -> None:
    if not reason.get("key"):
        raise ExitFormError("Choose a reason for separation")
    if reason["key"] == OTHER_REASON and not reason.get("other_text"):
        raise ExitFormError("Write the reason next to Other")


def _clean_rating(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not RATING_MIN <= value <= RATING_MAX:
        raise ExitFormError(f"The overall rating must be a number from {RATING_MIN} to {RATING_MAX}")
    return value


def merge_employee(current: Dict[str, Any], raw: Any, *, submit: bool = False) -> Dict[str, Any]:
    """Apply what the employee typed to the saved answers. Unknown keys are refused, not ignored.

    A draft may be partial. With submit=True the answers must be complete enough to hand back:
    a reason for separation and an overall rating.
    """
    if not isinstance(raw, dict):
        raise ExitFormError("The answers are missing")
    unknown = sorted(set(raw) - _EMPLOYEE_KEYS)
    if unknown:
        raise ExitFormError(f"Unknown answer: {unknown[0]}")

    merged = copy.deepcopy(current)
    if "reason" in raw:
        merged["reason"] = _clean_reason(raw["reason"])
    if "employee_comments" in raw:
        merged["employee_comments"] = _text(raw["employee_comments"], "Employee comments", LIMITS["comments"], multiline=True)
    if "answers" in raw:
        if not isinstance(raw["answers"], dict) or set(raw["answers"]) - _QUESTION_KEYS:
            raise ExitFormError("The answers to the questions are not valid")
        numbers = {k: i + 1 for i, (k, _) in enumerate(QUESTIONS)}
        for key, value in raw["answers"].items():
            merged["answers"][key] = _text(value, f"Answer {numbers[key]}", LIMITS["answer"], multiline=True)
    if "rating" in raw:
        merged["rating"] = _clean_rating(raw["rating"])
    if "issues" in raw:
        if not isinstance(raw["issues"], dict) or set(raw["issues"]) - _ISSUE_KEYS:
            raise ExitFormError("The issues table is not valid")
        for key, value in raw["issues"].items():
            if value not in (None, *ISSUE_IMPACTS):
                raise ExitFormError("Each issue is either a negative or a positive impact")
            merged["issues"][key] = value
    if "issues_other_text" in raw:
        merged["issues_other_text"] = _text(raw["issues_other_text"], "The text next to Other", LIMITS["other"], multiline=False)

    if merged["issues"].get(OTHER_REASON) is None:
        merged["issues_other_text"] = ""  # the written part only means something while it is marked

    if submit:
        _require_reason(merged["reason"])
        if merged["rating"] is None:
            raise ExitFormError("Choose the overall job satisfaction rating")
        if merged["issues"].get(OTHER_REASON) and not merged["issues_other_text"]:
            raise ExitFormError("Write what the Other issue is")
    return merged


def merge_hr(current: Dict[str, Any], raw: Any, *, finalise: bool = False, employee: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Apply HR's part. With finalise=True a reason and the rehire answer must be there."""
    if not isinstance(raw, dict):
        raise ExitFormError("HR's part is missing")
    unknown = sorted(set(raw) - _HR_KEYS)
    if unknown:
        raise ExitFormError(f"Unknown detail: {unknown[0]}")

    merged = copy.deepcopy(current)
    if "reason" in raw:
        merged["reason"] = _clean_reason(raw["reason"])
    if "hr_comments" in raw:
        merged["hr_comments"] = _text(raw["hr_comments"], "HR comments", LIMITS["comments"], multiline=True)
    if "eligible_for_rehire" in raw:
        value = raw["eligible_for_rehire"]
        if value not in (None, *REHIRE_CHOICES):
            raise ExitFormError("Eligible for rehire is either Yes or No")
        merged["eligible_for_rehire"] = value

    if finalise:
        _require_reason(effective_reason(employee or {}, merged))
        if merged["eligible_for_rehire"] is None:
            raise ExitFormError("Choose Yes or No for Eligible for Rehire")
    return merged


def effective_reason(employee: Dict[str, Any], hr: Dict[str, Any]) -> Dict[str, Any]:
    """HR's correction if there is one, otherwise what the employee ticked."""
    if (hr.get("reason") or {}).get("key"):
        return hr["reason"]
    return employee.get("reason") or empty_reason()


def combined(employee: Dict[str, Any], hr: Dict[str, Any]) -> Dict[str, Any]:
    """What the PDF draws: the employee's answers with HR's part on top."""
    base = empty_employee()
    base.update(copy.deepcopy(employee or {}))
    return {
        **base,
        "reason": effective_reason(employee or {}, hr or {}),
        "hr_comments": (hr or {}).get("hr_comments", ""),
        "eligible_for_rehire": (hr or {}).get("eligible_for_rehire"),
    }


def reason_label(reason: Dict[str, Any]) -> str:
    """e.g. 'Voluntary: Career Growth' (for lists)."""
    for group in REASON_GROUPS:
        if group["key"] == reason.get("group"):
            for key, label in group["reasons"]:
                if key == reason.get("key"):
                    text = f"{group['label']}: {label}"
                    return f"{text} ({reason['other_text']})" if key == OTHER_REASON and reason.get("other_text") else text
    return ""
