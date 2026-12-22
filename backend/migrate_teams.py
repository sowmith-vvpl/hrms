#!/usr/bin/env python3
"""
Team Management Database Migration Script
Automatically creates teams and team_members tables

Run this ONCE before starting the backend server:
  python migrate_teams.py

This script will:
1. Connect to your MySQL database
2. Create teams table (if not exists)
3. Create team_members table (if not exists)
4. Verify tables were created
5. Exit with success message
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.config import settings
from app.core.database import engine, Base
from app.models.team import Team, TeamMember
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def migrate_teams():
    """Create all team-related tables"""
    try:
        logger.info("=" * 80)
        logger.info("TEAM MANAGEMENT DATABASE MIGRATION")
        logger.info("=" * 80)
        
        logger.info(f"Database: {settings.MYSQL_DATABASE}")
        logger.info(f"Host: {settings.MYSQL_HOST}")
        logger.info(f"User: {settings.MYSQL_USER}")
        
        logger.info("\n📊 Creating database tables...")
        
        # Create all tables defined in models
        Base.metadata.create_all(bind=engine)
        
        logger.info("✅ Teams table created (or already exists)")
        logger.info("✅ Team Members table created (or already exists)")
        
        logger.info("\n🔍 Verifying tables...")
        
        # Try to query to verify tables exist
        from sqlalchemy import text
        with engine.connect() as connection:
            # Check teams table
            result = connection.execute(text(
                "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES "
                "WHERE TABLE_SCHEMA = :db AND TABLE_NAME = 'teams'"
            ), {"db": settings.MYSQL_DATABASE})
            
            if result.fetchone():
                logger.info("✅ teams table verified")
            else:
                logger.error("❌ teams table NOT found")
                return False
            
            # Check team_members table
            result = connection.execute(text(
                "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES "
                "WHERE TABLE_SCHEMA = :db AND TABLE_NAME = 'team_members'"
            ), {"db": settings.MYSQL_DATABASE})
            
            if result.fetchone():
                logger.info("✅ team_members table verified")
            else:
                logger.error("❌ team_members table NOT found")
                return False
            
            # Check teams table structure
            result = connection.execute(text("DESCRIBE teams"))
            columns = [row[0] for row in result.fetchall()]
            
            expected_columns = [
                'team_id', 'team_name', 'team_description', 'team_lead_id',
                'department', 'created_date', 'updated_date', 'is_active'
            ]
            
            logger.info("\n📋 Teams table columns:")
            for col in columns:
                logger.info(f"   ✓ {col}")
            
            # Check team_members table structure
            result = connection.execute(text("DESCRIBE team_members"))
            columns = [row[0] for row in result.fetchall()]
            
            expected_members_columns = [
                'team_member_id', 'team_id', 'user_id', 'role_in_team',
                'join_date', 'is_active'
            ]
            
            logger.info("\n📋 Team Members table columns:")
            for col in columns:
                logger.info(f"   ✓ {col}")
        
        logger.info("\n" + "=" * 80)
        logger.info("✅ MIGRATION SUCCESSFUL!")
        logger.info("=" * 80)
        logger.info("\n📝 Next steps:")
        logger.info("   1. Start the backend server: python main.py")
        logger.info("   2. Navigate to System Administration → Team Management")
        logger.info("   3. Create your first team!")
        logger.info("\n")
        
        return True
        
    except Exception as e:
        logger.error("=" * 80)
        logger.error(f"❌ MIGRATION FAILED: {str(e)}")
        logger.error("=" * 80)
        logger.error("\n🔧 Troubleshooting:")
        logger.error("   1. Verify MySQL is running")
        logger.error("   2. Check database credentials in .env file")
        logger.error("   3. Verify database exists and is accessible")
        logger.error("   4. Check error message above for details")
        logger.error("\n")
        return False


if __name__ == '__main__':
    success = migrate_teams()
    sys.exit(0 if success else 1)
