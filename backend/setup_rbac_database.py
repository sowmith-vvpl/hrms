"""
Phase 1: RBAC Database Setup Script
Creates role_permissions table, adds role column to users, seeds default roles
Run this ONCE to initialize the RBAC system
"""

import mysql.connector
from mysql.connector import Error
import json
from app.core.config import settings

# Permission templates for each role
ROLE_PERMISSIONS = {
    "HR Executive": {
        "dashboard": {"view": True, "create": False, "edit": False, "delete": False},
        "recruitment": {"view": True, "create": False, "edit": False, "delete": False},
        "evaluation": {"view": True, "create": False, "edit": False, "delete": False},
        "reports": {"view": True, "create": False, "edit": False, "delete": False},
        "employees": {"view": True, "create": False, "edit": False, "delete": False},
        "attendance": {"view": True, "create": False, "edit": False, "delete": False},
        "assets": {"view": False, "create": False, "edit": False, "delete": False},
        "communication": {"view": True, "create": False, "edit": False, "delete": False},
        "administration": {"view": False, "create": False, "edit": False, "delete": False},
        "organizationTree": {"view": False, "create": False, "edit": False, "delete": False}
    },
    "HR Manager": {
        "dashboard": {"view": True, "create": False, "edit": False, "delete": False},
        "recruitment": {"view": True, "create": True, "edit": True, "delete": False},
        "evaluation": {"view": True, "create": True, "edit": True, "delete": False},
        "reports": {"view": True, "create": True, "edit": True, "delete": False},
        "employees": {"view": True, "create": True, "edit": True, "delete": False},
        "attendance": {"view": True, "create": True, "edit": True, "delete": False},
        "assets": {"view": True, "create": True, "edit": True, "delete": False},
        "communication": {"view": True, "create": True, "edit": True, "delete": False},
        "administration": {"view": False, "create": False, "edit": False, "delete": False},
        "organizationTree": {"view": True, "create": False, "edit": False, "delete": False}
    },
    "HR Administrator": {
        "dashboard": {"view": True, "create": True, "edit": True, "delete": False},
        "recruitment": {"view": True, "create": True, "edit": True, "delete": True},
        "evaluation": {"view": True, "create": True, "edit": True, "delete": True},
        "reports": {"view": True, "create": True, "edit": True, "delete": True},
        "employees": {"view": True, "create": True, "edit": True, "delete": True},
        "attendance": {"view": True, "create": True, "edit": True, "delete": True},
        "assets": {"view": True, "create": True, "edit": True, "delete": True},
        "communication": {"view": True, "create": True, "edit": True, "delete": True},
        "administration": {"view": True, "create": True, "edit": True, "delete": False},
        "organizationTree": {"view": True, "create": True, "edit": True, "delete": True}
    },
    "Finance Lead": {
        "dashboard": {"view": True, "create": False, "edit": False, "delete": False},
        "recruitment": {"view": False, "create": False, "edit": False, "delete": False},
        "evaluation": {"view": False, "create": False, "edit": False, "delete": False},
        "reports": {"view": True, "create": True, "edit": False, "delete": False},
        "employees": {"view": True, "create": False, "edit": False, "delete": False},
        "attendance": {"view": False, "create": False, "edit": False, "delete": False},
        "assets": {"view": False, "create": False, "edit": False, "delete": False},
        "communication": {"view": False, "create": False, "edit": False, "delete": False},
        "administration": {"view": False, "create": False, "edit": False, "delete": False},
        "organizationTree": {"view": False, "create": False, "edit": False, "delete": False}
    },
    "Admin": {
        "dashboard": {"view": True, "create": True, "edit": True, "delete": True},
        "recruitment": {"view": True, "create": True, "edit": True, "delete": True},
        "evaluation": {"view": True, "create": True, "edit": True, "delete": True},
        "reports": {"view": True, "create": True, "edit": True, "delete": True},
        "employees": {"view": True, "create": True, "edit": True, "delete": True},
        "attendance": {"view": True, "create": True, "edit": True, "delete": True},
        "assets": {"view": True, "create": True, "edit": True, "delete": True},
        "communication": {"view": True, "create": True, "edit": True, "delete": True},
        "administration": {"view": True, "create": True, "edit": True, "delete": True},
        "organizationTree": {"view": True, "create": True, "edit": True, "delete": True}
    }
}

ROLE_DESCRIPTIONS = {
    "HR Executive": "Entry-level HR role with read-only access",
    "HR Manager": "Mid-level HR role with create and edit access",
    "HR Administrator": "Administrative HR role with full control except payroll",
    "Finance Lead": "Finance role with payroll and reporting access",
    "Admin": "Full system access to all modules"
}

def setup_rbac_database():
    """Setup RBAC system in database"""
    
    connection = None
    try:
        print("=" * 70)
        print("HRMS RBAC DATABASE SETUP - Phase 1")
        print("=" * 70)
        
        # Connect to MySQL
        print("\n📍 Step 1: Connecting to MySQL...")
        connection = mysql.connector.connect(
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            user=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            database=settings.MYSQL_DATABASE,
            charset='utf8mb4',
            autocommit=False
        )
        
        if connection.is_connected():
            print("✅ Connected to MySQL")
            cursor = connection.cursor()
            
            # Step 2: Create users table if doesn't exist
            print("\n📍 Step 2: Ensuring users table exists...")
            create_users_sql = """
            CREATE TABLE IF NOT EXISTS `users` (
              `id` int NOT NULL AUTO_INCREMENT,
              `user_id` varchar(50) NOT NULL UNIQUE,
              `username` varchar(100) NOT NULL UNIQUE,
              `email` varchar(255) NOT NULL UNIQUE,
              `full_name` varchar(255),
              `phone` varchar(20),
              `password_hash` varchar(255) NOT NULL,
              `role` varchar(100) DEFAULT 'HR Executive',
              `created_at` timestamp DEFAULT CURRENT_TIMESTAMP,
              `updated_at` timestamp DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
              `last_login` timestamp NULL DEFAULT NULL,
              `is_active` tinyint(1) DEFAULT '1',
              PRIMARY KEY (`id`),
              UNIQUE KEY `user_id` (`user_id`),
              UNIQUE KEY `username` (`username`),
              UNIQUE KEY `email` (`email`),
              KEY `idx_user_id` (`user_id`),
              KEY `idx_username` (`username`),
              KEY `idx_email` (`email`),
              KEY `idx_role` (`role`),
              KEY `idx_is_active` (`is_active`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
            """
            cursor.execute(create_users_sql)
            connection.commit()
            print("✅ Ensured users table exists")
            
            # Step 3: Create role_permissions table
            print("\n📍 Step 3: Creating role_permissions table...")
            create_table_sql = """
            CREATE TABLE IF NOT EXISTS `role_permissions` (
              `id` int NOT NULL AUTO_INCREMENT,
              `role` varchar(100) NOT NULL UNIQUE,
              `permissions` json NOT NULL,
              `description` text,
              `created_by` varchar(100),
              `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
              `updated_by` varchar(100),
              `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
              PRIMARY KEY (`id`),
              UNIQUE KEY `unique_role` (`role`),
              KEY `idx_role` (`role`),
              KEY `idx_updated_at` (`updated_at`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
            """
            cursor.execute(create_table_sql)
            connection.commit()
            print("✅ Created role_permissions table")
            
            # Step 4: Create index on role column
            print("\n📍 Step 4: Creating index on users.role...")
            try:
                cursor.execute("CREATE INDEX idx_role ON users(role)")
                connection.commit()
                print("✅ Created index on users.role")
            except mysql.connector.errors.ProgrammingError as e:
                if "Duplicate key name" in str(e):
                    print("⚠️  Index already exists")
                else:
                    raise
            
            # Step 5: Clear existing roles (optional, comment out if you want to keep existing)
            print("\n📍 Step 5: Clearing existing roles (preparation)...")
            cursor.execute("DELETE FROM role_permissions")
            connection.commit()
            print("✅ Cleared existing roles")
            
            # Step 6: Seed default roles
            print("\n📍 Step 6: Seeding default roles...")
            insert_sql = """
            INSERT INTO role_permissions (role, permissions, description, created_by) 
            VALUES (%s, %s, %s, 'admin')
            """
            
            for role_name, permissions in ROLE_PERMISSIONS.items():
                permissions_json = json.dumps(permissions)
                description = ROLE_DESCRIPTIONS.get(role_name, "")
                
                cursor.execute(insert_sql, (role_name, permissions_json, description))
                print(f"  ✅ Seeded role: {role_name}")
            
            connection.commit()
            print("✅ All roles seeded successfully")
            
            # Step 7: Verification
            print("\n📍 Step 7: Verifying setup...")
            
            # Verify role_permissions table
            cursor.execute("SELECT COUNT(*) as count FROM role_permissions")
            result = cursor.fetchone()
            role_count = result[0] if result else 0
            print(f"  ✅ role_permissions table: {role_count} roles")
            
            # Verify users.role column
            cursor.execute("DESCRIBE users")
            columns = [col[0] for col in cursor.fetchall()]
            if 'role' in columns:
                print(f"  ✅ users table has role column")
            else:
                print(f"  ❌ users table missing role column")
            
            # Show all seeded roles
            cursor.execute("SELECT role, JSON_KEYS(permissions) FROM role_permissions")
            print(f"\n  Seeded Roles:")
            for role, keys in cursor.fetchall():
                print(f"    • {role}")
            
            # Success summary
            print("\n" + "=" * 70)
            print("✅ PHASE 1 COMPLETE: DATABASE SETUP SUCCESSFUL")
            print("=" * 70)
            print("\nNext: Phase 2 - Backend Models & Schemas")
            print("Run: python app/models/role_permission.py")
            
            cursor.close()
            
    except Error as e:
        print(f"\n❌ Database Error: {e}")
        if connection:
            connection.rollback()
        raise
    finally:
        if connection and connection.is_connected():
            connection.close()
            print("\n📍 Closed database connection")

if __name__ == "__main__":
    setup_rbac_database()
