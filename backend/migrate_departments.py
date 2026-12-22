"""
Database migration script to create departments table
Run once to initialize the departments table in the database
"""

from app.core.database import engine, Base
from app.models.department import Department

def migrate():
    """Create departments table"""
    print("Creating departments table...")
    
    # Create the table
    Base.metadata.create_all(bind=engine)
    
    print("✅ Departments table created successfully!")
    print("\nTo insert initial departments, use the API:")
    print("POST /api/admin/departments")
    print("""
{
  "department_name": "Human Resources",
  "department_code": "HR",
  "description": "Human Resources Department"
}
""")

if __name__ == "__main__":
    migrate()
