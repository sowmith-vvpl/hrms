"""
Company assets issued to people in the Employee Directory.

Two categories:
  - phone_sim  — mobile + SIM (company phone number lives on the employee profile too)
  - other      — laptop / peripherals / anything else on the Other Asset form
"""

from datetime import date, datetime

from sqlalchemy import Column, Date, DateTime, Integer, JSON, String, Text

from app.core.database import Base

ASSET_CATEGORIES = ("phone_sim", "other")
ASSET_STATUSES = ("assigned", "returned")


class AssetHandover(Base):
    __tablename__ = "asset_handovers"

    id = Column(Integer, primary_key=True, autoincrement=True)

    category = Column(String(20), nullable=False, index=True)  # phone_sim | other
    status = Column(String(20), nullable=False, default="assigned", index=True)

    employee_profile_id = Column(Integer, nullable=False, index=True)
    employee_code = Column(String(50), nullable=False)  # snapshot of business Emp ID
    employee_name = Column(String(150), nullable=False)
    department = Column(String(255), nullable=True)

    # Phone / SIM
    mobile_number = Column(String(30), nullable=True, index=True)  # normalized company phone
    mobile_digits = Column(String(20), nullable=True, index=True)  # digits-only for search
    sim_number = Column(String(60), nullable=True)
    asset_code = Column(String(80), nullable=True)  # handset / primary tag
    particulars = Column(String(255), nullable=True)  # e.g. "Mobile Phone + SIM"

    # Other assets: list of {particulars, cft_tag_no, serial_number, qty, remarks}
    items = Column(JSON, nullable=True)

    transfer_no = Column(String(60), nullable=True)
    handover_date = Column(Date, nullable=False, index=True)
    returned_date = Column(Date, nullable=True, index=True)
    handed_over_by = Column(String(150), nullable=True)
    remarks = Column(Text, nullable=True)

    created_by = Column(String(50), nullable=True)
    created_by_name = Column(String(255), nullable=True)
    updated_by = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f"<AssetHandover {self.id} {self.category} {self.employee_code}>"
