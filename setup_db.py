#!/usr/bin/env python3
"""
Database setup script for Botolan MPS Information System
Creates all necessary tables and initializes the system
"""

import pymysql
import sys
from werkzeug.security import generate_password_hash

# Database configuration
DB_HOST = 'localhost'
DB_USER = 'root'
DB_PASSWORD = ''
DB_NAME = 'botolan_mps'
DB_PORT = 3306

# SQL to create database
CREATE_DATABASE_SQL = f"CREATE DATABASE IF NOT EXISTS {DB_NAME} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"

# SQL to create tables
CREATE_TABLES_SQL = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id INT PRIMARY KEY AUTO_INCREMENT,
        password_hash VARCHAR(255) NOT NULL,
        email VARCHAR(255),
        email_reset_key VARCHAR(255),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_login TIMESTAMP NULL DEFAULT NULL,
        INDEX idx_email (email)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS officers (
        id INT PRIMARY KEY AUTO_INCREMENT,
        last_name VARCHAR(100) NOT NULL,
        first_name VARCHAR(100) NOT NULL,
        middle_name VARCHAR(100),
        badge_number VARCHAR(50) UNIQUE,
        rank VARCHAR(100),
        position VARCHAR(100),
        date_birth DATE,
        place_birth VARCHAR(200),
        blood_type VARCHAR(10),
        height DECIMAL(5,2),
        weight DECIMAL(5,2),
        civil_status VARCHAR(50),
        contact_mobile VARCHAR(20),
        email VARCHAR(255),
        profile_picture_path VARCHAR(500),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        INDEX idx_last_name (last_name),
        INDEX idx_badge_number (badge_number),
        INDEX idx_created_at (created_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS officer_pds (
        id INT PRIMARY KEY AUTO_INCREMENT,
        officer_id INT NOT NULL,
        personal_info LONGTEXT,
        family_info LONGTEXT,
        education LONGTEXT,
        eligibility LONGTEXT,
        work_experience LONGTEXT,
        submission_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        FOREIGN KEY (officer_id) REFERENCES officers(id) ON DELETE CASCADE,
        UNIQUE INDEX idx_officer_id (officer_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS officer_saln (
        id INT PRIMARY KEY AUTO_INCREMENT,
        officer_id INT NOT NULL,
        saln_data LONGTEXT,
        submission_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        FOREIGN KEY (officer_id) REFERENCES officers(id) ON DELETE CASCADE,
        UNIQUE INDEX idx_officer_saln (officer_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS officer_attachments (
        id INT PRIMARY KEY AUTO_INCREMENT,
        officer_id INT NOT NULL,
        file_name VARCHAR(500) NOT NULL,
        file_path VARCHAR(500) NOT NULL,
        file_type VARCHAR(50),
        category VARCHAR(50),
        uploaded_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (officer_id) REFERENCES officers(id) ON DELETE CASCADE,
        INDEX idx_officer_id (officer_id),
        INDEX idx_category (category),
        INDEX idx_uploaded_date (uploaded_date)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS excel_templates (
        id INT PRIMARY KEY AUTO_INCREMENT,
        template_name VARCHAR(255) NOT NULL,
        template_fields LONGTEXT,
        template_file_path VARCHAR(500),
        created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        INDEX idx_template_name (template_name)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """,
    """
    CREATE TABLE IF NOT EXISTS system_backups (
        id INT PRIMARY KEY AUTO_INCREMENT,
        backup_file_path VARCHAR(500) NOT NULL,
        backup_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        file_size BIGINT,
        description TEXT,
        restoration_point BOOLEAN DEFAULT FALSE,
        INDEX idx_backup_date (backup_date)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
]

def setup_database():
    """Create database and tables, insert initial data"""
    try:
        # Connect to MySQL without database selected
        print("Connecting to MySQL server...")
        connection = pymysql.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASSWORD,
            port=DB_PORT,
            charset='utf8mb4'
        )
        
        with connection.cursor() as cursor:
            # Create database
            print("Creating database...")
            cursor.execute(CREATE_DATABASE_SQL)
            connection.commit()
            print(f"✓ Database '{DB_NAME}' created/verified")
        
        connection.close()
        
        # Connect to the specific database
        print("Connecting to Botolan MPS database...")
        connection = pymysql.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME,
            port=DB_PORT,
            charset='utf8mb4'
        )
        
        with connection.cursor() as cursor:
            # Create tables
            print("Creating tables...")
            for i, table_sql in enumerate(CREATE_TABLES_SQL, 1):
                cursor.execute(table_sql)
                connection.commit()
                print(f"✓ Table {i}/7 created")
            
            # Insert initial admin user
            print("Setting up admin user...")
            admin_password_hash = generate_password_hash('admin')
            insert_admin_sql = """
            INSERT INTO users (password_hash, email) 
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE password_hash = %s;
            """
            cursor.execute(insert_admin_sql, (admin_password_hash, None, admin_password_hash))
            connection.commit()
            print("✓ Admin user created (password: 'admin')")
        
        connection.close()
        print("\n" + "="*50)
        print("DATABASE SETUP COMPLETED SUCCESSFULLY!")
        print("="*50)
        print("Admin Login:")
        print("  Password: admin")
        print("\nNext steps:")
        print("1. Start XAMPP MySQL service")
        print("2. Run: run.bat")
        print("3. Access system at: http://localhost:7868")
        print("="*50)
        
    except pymysql.Error as e:
        print(f"\n✗ Database error: {e}")
        print("\nMake sure:")
        print("- XAMPP MySQL service is running")
        print("- MySQL is on localhost:3306")
        print("- Root user has no password (default XAMPP config)")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Error: {e}")
        sys.exit(1)

if __name__ == '__main__':
    setup_database()
