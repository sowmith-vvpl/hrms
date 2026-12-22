"""
Script to create HRMS database and test connection
Run this once to set up the database
"""

import mysql.connector
from mysql.connector import Error
from app.core.config import settings

def create_hrms_database():
    """Create HRMS database if it doesn't exist"""
    
    try:
        # Connect to MySQL without specifying database
        print("🔌 Connecting to MySQL...")
        connection = mysql.connector.connect(
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            user=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            charset='utf8mb4',
            autocommit=True
        )
        
        print("✅ Connected to MySQL!")
        
        if connection.is_connected():
            cursor = connection.cursor()
            
            # Create database
            print(f"📦 Creating database '{settings.MYSQL_DATABASE}'...")
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS {settings.MYSQL_DATABASE} "
                f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            print(f"✅ Database '{settings.MYSQL_DATABASE}' ready!")
            
            # List all databases
            print("\n📋 Existing databases:")
            cursor.execute("SHOW DATABASES")
            databases = cursor.fetchall()
            for db in databases:
                print(f"   • {db[0]}")
            
            cursor.close()
            connection.close()
            print("\n✅ Database setup complete!")
            return True
            
    except Error as e:
        print(f"\n❌ Error: {e}")
        print("\nTroubleshooting:")
        print(f"  • Host: {settings.MYSQL_HOST}")
        print(f"  • Port: {settings.MYSQL_PORT}")
        print(f"  • User: {settings.MYSQL_USER}")
        print(f"  • Password: {'*' * len(settings.MYSQL_PASSWORD)}")
        print(f"  • Database: {settings.MYSQL_DATABASE}")
        return False


if __name__ == "__main__":
    print("=" * 50)
    print("HRMS Database Setup")
    print("=" * 50)
    print()
    
    success = create_hrms_database()
    
    if success:
        print("\n" + "=" * 50)
        print("✅ Ready to launch backend!")
        print("=" * 50)
        print("\nNext step: python main.py")
    else:
        print("\n" + "=" * 50)
        print("❌ Database setup failed")
        print("=" * 50)
