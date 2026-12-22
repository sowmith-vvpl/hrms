"""
Seed script to populate initial departments
Run this once to add sample departments to the database
"""

from app.core.database import engine, Base
from app.models.department import Department
from sqlalchemy.orm import sessionmaker

# Create session
Session = sessionmaker(bind=engine)
db = Session()

# Sample departments
sample_departments = [
    {"name": "Human Resources", "code": "HR", "desc": "Human Resources Department"},
    {"name": "Finance", "code": "FIN", "desc": "Finance and Accounting Department"},
    {"name": "Information Technology", "code": "IT", "desc": "Information Technology Department"},
    {"name": "Operations", "code": "OPS", "desc": "Operations Management Department"},
    {"name": "Marketing", "code": "MKT", "desc": "Marketing and Communications Department"},
    {"name": "Sales", "code": "SALES", "desc": "Sales Department"},
    {"name": "Customer Support", "code": "SUPP", "desc": "Customer Support Department"},
    {"name": "Research & Development", "code": "R&D", "desc": "Research and Development Department"},
]

try:
    # Clear existing departments
    db.query(Department).delete()
    db.commit()
    print("✅ Cleared existing departments")
    
    # Add sample departments
    for dept_data in sample_departments:
        dept = Department(
            department_name=dept_data["name"],
            department_code=dept_data["code"],
            description=dept_data["desc"],
            is_active=True
        )
        db.add(dept)
    
    db.commit()
    print("✅ Seeded 8 sample departments:")
    for dept_data in sample_departments:
        print(f"  - {dept_data['name']} ({dept_data['code']})")
    
except Exception as e:
    db.rollback()
    print(f"❌ Error: {e}")
finally:
    db.close()
