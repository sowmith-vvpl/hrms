"""
The relieving letter, prepared automatically on a resignation's last working day.

When a resignation reaches its last working day (and any day after, if nobody looked that day) the
letter is created once, dated the last working day, from what is already in the directory: the name,
employee ID, designation, date of joining and the last working day. Nothing is typed and nothing is
printed; HR opens it from the profile (or the person's letters) and prints it.

  - It is the company's one relieving letter, identical for everybody: only the name, ID, designation
    and dates change.
  - A resignation that is revoked before its last day never gets a letter.
  - If a letter cannot be prepared (for example a name with a character the letter cannot print) it is
    skipped and logged; HR generates it by hand and the profile says so.
"""

import logging
import re
from datetime import date
from typing import Optional

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.letters import service as letters
from app.models.audit_log import AuditLog
from app.models.employee_exit import EXIT_COMPLETED, EXIT_OPEN, EmployeeExit
from app.models.employee_letter import EmployeeLetter
from app.models.employee_profile import EmployeeProfile

logger = logging.getLogger(__name__)

TEMPLATE = "relieving"  # the one company relieving letter, the same for everybody
SYSTEM_USER = "system"
SYSTEM_NAME = "System (automatic)"
MAX_PER_PASS = 50  # a pass never does unbounded work on a screen load

_gave_up: set = set()  # resignation ids whose letter could not be prepared (until the server restarts)

_UNPRINTABLE = re.compile(r"[^\w .,&()'’/\-–]", re.UNICODE)  # what the letter's text fields can print


def _printable(value: Optional[str], limit: int, fallback: str) -> str:
    """The directory accepts more than a letter field does (a stray '#', '@' or an over-long value).
    The letter must still be prepared on its own, so such characters are dropped and the length is
    cut at a whole word, instead of the letter being refused."""
    text = " ".join(_UNPRINTABLE.sub("", value or "").split())
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] if " " in text[:limit] else text[:limit]
    return text.strip() or fallback


def fields_for(profile: EmployeeProfile, row: EmployeeExit) -> dict:
    """What the letter needs, taken from the directory. The letter is dated the last working day."""
    full_name = _printable(profile.full_name, 150, "Employee")
    return {
        "letter_date": row.last_working_day.isoformat(),
        "recipient_name": full_name,
        "salutation_name": _printable(full_name.split(" ")[0], 60, full_name),
        "employee_id": _printable(profile.employee_id, 50, "-"),
        "designation": _printable(profile.designation, 100, "Employee"),
        "joining_date": min(profile.date_of_joining, row.last_working_day).isoformat(),
        "last_working_day": row.last_working_day.isoformat(),
    }


def letter_for_exit(db: Session, exit_id: int) -> Optional[EmployeeLetter]:
    return db.query(EmployeeLetter).filter(EmployeeLetter.exit_id == exit_id).first()


def letter_meta(letter: EmployeeLetter) -> dict:
    """A letter as the screens see it. Never the amount (relieving letters have none)."""
    try:
        template = letters.get_template(letter.template_key)
        title = template["title"]
        family = letters.letter_fonts.family_name(template)
    except letters.LetterInputError:
        title, family = letter.template_key, "Aptos"  # the template file was removed later
    return {
        "id": letter.id,
        "template_key": letter.template_key,
        "title": title,
        "employee_profile_id": letter.employee_profile_id,
        "recipient_name": letter.recipient_name,
        "letter_date": letter.letter_date.isoformat(),
        "created_by_name": letter.created_by_name,
        "created_at": letter.created_at.isoformat() + "Z",
        "exact_font": bool(letter.exact_font),
        "font_family": family,
        "automatic": letter.created_by == SYSTEM_USER,
    }


def _issue(db: Session, row: EmployeeExit, profile: EmployeeProfile) -> bool:
    template = letters.get_template(TEMPLATE)
    clean = letters.clean_fields(template, fields_for(profile, row))
    letters.validate_layout(template, clean)  # fit-check only — PDF is drawn once when first opened

    letter = EmployeeLetter(
        template_key=template["key"],
        template_version=template["version"],
        employee_profile_id=profile.id,
        recipient_name=clean["recipient_name"],
        letter_date=date.fromisoformat(str(clean["letter_date"])),
        fields=clean,
        exact_font=letters.template_font_status(template)["exact"],
        created_by=SYSTEM_USER,
        created_by_name=SYSTEM_NAME,
        exit_id=row.id,
    )
    db.add(letter)
    db.flush()
    db.add(AuditLog(
        action="LETTER_AUTO",
        module="Letters",
        entity_type="letter",
        entity_id=str(letter.id),
        entity_name=letter.recipient_name,
        description=f"Prepared the relieving letter of employee record '{letter.recipient_name}' on their last working day",
        details={"template": template["key"], "exit_id": row.id, "prepared_by": "automatic, on the last working day"},
        success=True,
    ))
    db.commit()
    return True


def issue_due(db: Session, today: date) -> int:
    """Create the relieving letter of every resignation whose last working day is today or has passed
    and that has none yet. Safe to call on every read; never raises."""
    try:
        due = (
            db.query(EmployeeExit)
            .outerjoin(EmployeeLetter, EmployeeLetter.exit_id == EmployeeExit.id)
            .filter(
                EmployeeExit.status.in_([EXIT_OPEN, EXIT_COMPLETED]),
                EmployeeExit.last_working_day <= today,
                EmployeeLetter.id.is_(None),
            )
            .order_by(EmployeeExit.id)
            .limit(MAX_PER_PASS)
            .all()
        )
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error(f"Could not look for relieving letters that are due: {exc}")
        return 0

    created = 0
    for row in due:
        if row.id in _gave_up:
            continue
        try:
            profile = db.query(EmployeeProfile).filter(EmployeeProfile.id == row.employee_profile_id).first()
            if profile and _issue(db, row, profile):
                created += 1
        except IntegrityError:
            db.rollback()  # another request prepared it first
        except SQLAlchemyError as exc:
            db.rollback()  # a database hiccup: tried again on the next read
            logger.warning(f"The relieving letter for resignation {row.id} could not be saved yet: {exc}")
        except (letters.LetterInputError, ValueError) as exc:
            db.rollback()
            _gave_up.add(row.id)  # the details themselves are unusable; do not retry on every screen load
            logger.warning(f"The relieving letter for resignation {row.id} could not be prepared: {exc}")
        except Exception as exc:  # drawing problems must never break the screen that asked
            db.rollback()
            logger.error(f"Unexpected problem preparing the relieving letter for resignation {row.id}: {exc}")
    return created
