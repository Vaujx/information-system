"""
Botolan MPS Backup & Restore System
Handles complete system backups and restoration
"""

import os
import json
import zipfile
import shutil
import subprocess
import pymysql
from datetime import datetime
from config import Config
from database import execute_query, execute_insert, execute_update

class BackupManager:
    """Manages system backups and restoration"""
    
    def __init__(self):
        self.backup_folder = Config.BACKUP_FOLDER
        self.upload_folder = Config.UPLOAD_FOLDER
        self.db_host = Config.DB_HOST
        self.db_user = Config.DB_USER
        self.db_password = Config.DB_PASSWORD
        self.db_name = Config.DB_NAME
        self.db_port = Config.DB_PORT
        
        # Create backup folder if it doesn't exist
        os.makedirs(self.backup_folder, exist_ok=True)
    
    def create_backup(self, description=""):
        """Create a complete system backup"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_name = f"botolan_mps_backup_{timestamp}"
            backup_path = os.path.join(self.backup_folder, f"{backup_name}.zip")
            temp_dir = os.path.join(self.backup_folder, backup_name)
            
            # Create temporary directory for backup contents
            os.makedirs(temp_dir, exist_ok=True)
            
            try:
                # 1. Dump MySQL database
                print(f"[Backup] Exporting database...")
                db_dump_file = os.path.join(temp_dir, "database_dump.sql")
                self._dump_database(db_dump_file)
                
                # 2. Copy uploads folder
                print(f"[Backup] Copying file attachments...")
                uploads_backup = os.path.join(temp_dir, "uploads")
                if os.path.exists(self.upload_folder):
                    shutil.copytree(self.upload_folder, uploads_backup)
                
                # 3. Create backup metadata
                print(f"[Backup] Creating backup metadata...")
                metadata = {
                    'backup_date': timestamp,
                    'description': description,
                    'system_version': '1.0',
                    'database_name': self.db_name,
                    'includes': ['database', 'file_attachments']
                }
                with open(os.path.join(temp_dir, "backup_metadata.json"), 'w') as f:
                    json.dump(metadata, f, indent=2)
                
                # 4. Create ZIP file
                print(f"[Backup] Creating backup archive...")
                shutil.make_archive(
                    os.path.join(self.backup_folder, backup_name),
                    'zip',
                    temp_dir
                )
                
                # 5. Record backup in database
                file_size = os.path.getsize(backup_path)
                query = """
                INSERT INTO system_backups 
                (backup_file_path, file_size, description, restoration_point)
                VALUES (%s, %s, %s, %s)
                """
                execute_insert(query, (backup_path, file_size, description, False))
                
                print(f"[Backup] SUCCESS: {backup_path}")
                return {
                    'success': True,
                    'backup_file': backup_path,
                    'file_size': file_size,
                    'timestamp': timestamp
                }
                
            finally:
                # Clean up temporary directory
                if os.path.exists(temp_dir):
                    shutil.rmtree(temp_dir)
        
        except Exception as e:
            print(f"[Backup] ERROR: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _dump_database(self, output_file):
        """Dump MySQL database to SQL file"""
        try:
            # Build mysqldump command
            if self.db_password:
                cmd = [
                    'mysqldump',
                    f'-h{self.db_host}',
                    f'-u{self.db_user}',
                    f'-p{self.db_password}',
                    f'-P{self.db_port}',
                    self.db_name
                ]
            else:
                cmd = [
                    'mysqldump',
                    f'-h{self.db_host}',
                    f'-u{self.db_user}',
                    f'-P{self.db_port}',
                    self.db_name
                ]
            
            # Execute mysqldump
            with open(output_file, 'w') as f:
                process = subprocess.Popen(cmd, stdout=f, stderr=subprocess.PIPE)
                _, stderr = process.communicate()
                
                if process.returncode != 0:
                    raise Exception(f"mysqldump failed: {stderr.decode()}")
        
        except FileNotFoundError:
            # Fallback: Use Python to dump database
            self._dump_database_python(output_file)
    
    def _dump_database_python(self, output_file):
        """Fallback method to dump database using Python"""
        try:
            connection = pymysql.connect(
                host=self.db_host,
                user=self.db_user,
                password=self.db_password,
                database=self.db_name,
                port=self.db_port
            )
            
            with connection.cursor() as cursor:
                # Get all table names
                cursor.execute("SHOW TABLES")
                tables = cursor.fetchall()
                
                with open(output_file, 'w') as f:
                    f.write("-- Botolan MPS Database Backup\n")
                    f.write(f"-- Backup Date: {datetime.now().isoformat()}\n\n")
                    
                    for table_tuple in tables:
                        table = table_tuple[0] if isinstance(table_tuple, tuple) else table_tuple
                        
                        # Get CREATE TABLE statement
                        cursor.execute(f"SHOW CREATE TABLE {table}")
                        create_table = cursor.fetchone()
                        if create_table:
                            f.write(f"{create_table[1]};\n\n")
                        
                        # Get table data
                        cursor.execute(f"SELECT * FROM {table}")
                        rows = cursor.fetchall()
                        
                        if rows:
                            # Get column names
                            cursor.execute(f"DESCRIBE {table}")
                            columns = cursor.fetchall()
                            col_names = [col[0] for col in columns]
                            
                            for row in rows:
                                values = []
                                for i, val in enumerate(row):
                                    if val is None:
                                        values.append("NULL")
                                    elif isinstance(val, str):
                                        values.append(f"'{pymysql.escape_string(val)}'")
                                    elif isinstance(val, bytes):
                                        values.append(f"'{pymysql.escape_string(val.decode())}'")
                                    else:
                                        values.append(str(val))
                                
                                col_list = ", ".join(col_names)
                                val_list = ", ".join(values)
                                f.write(f"INSERT INTO {table} ({col_list}) VALUES ({val_list});\n")
                            
                            f.write("\n")
            
            connection.close()
        
        except Exception as e:
            raise Exception(f"Python database dump failed: {e}")
    
    def restore_backup(self, backup_file):
        """Restore system from backup file"""
        try:
            if not os.path.exists(backup_file):
                return {
                    'success': False,
                    'error': 'Backup file not found'
                }
            
            print(f"[Restore] Starting restoration from {backup_file}")
            
            # Create temporary directory for extraction
            temp_dir = os.path.join(self.backup_folder, "restore_temp")
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)
            os.makedirs(temp_dir)
            
            try:
                # 1. Extract backup file
                print(f"[Restore] Extracting backup...")
                with zipfile.ZipFile(backup_file, 'r') as zip_ref:
                    zip_ref.extractall(temp_dir)
                
                # 2. Check metadata
                metadata_file = os.path.join(temp_dir, "backup_metadata.json")
                if os.path.exists(metadata_file):
                    with open(metadata_file, 'r') as f:
                        metadata = json.load(f)
                    print(f"[Restore] Backup date: {metadata.get('backup_date')}")
                
                # 3. Restore database
                print(f"[Restore] Restoring database...")
                db_dump_file = os.path.join(temp_dir, "database_dump.sql")
                if os.path.exists(db_dump_file):
                    self._restore_database(db_dump_file)
                
                # 4. Restore file attachments
                print(f"[Restore] Restoring file attachments...")
                uploads_backup = os.path.join(temp_dir, "uploads")
                if os.path.exists(uploads_backup):
                    # Backup current uploads
                    current_uploads = self.upload_folder
                    if os.path.exists(current_uploads):
                        backup_current = f"{current_uploads}_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                        shutil.move(current_uploads, backup_current)
                    
                    # Restore from backup
                    shutil.move(uploads_backup, current_uploads)
                
                print(f"[Restore] SUCCESS")
                return {
                    'success': True,
                    'message': 'Backup restored successfully'
                }
                
            finally:
                # Clean up temporary directory
                if os.path.exists(temp_dir):
                    shutil.rmtree(temp_dir)
        
        except Exception as e:
            print(f"[Restore] ERROR: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _restore_database(self, sql_file):
        """Restore database from SQL dump file"""
        try:
            # Try using mysql command
            if self.db_password:
                cmd = [
                    'mysql',
                    f'-h{self.db_host}',
                    f'-u{self.db_user}',
                    f'-p{self.db_password}',
                    f'-P{self.db_port}',
                    self.db_name
                ]
            else:
                cmd = [
                    'mysql',
                    f'-h{self.db_host}',
                    f'-u{self.db_user}',
                    f'-P{self.db_port}',
                    self.db_name
                ]
            
            with open(sql_file, 'r') as f:
                process = subprocess.Popen(cmd, stdin=f, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                stdout, stderr = process.communicate()
                
                if process.returncode != 0:
                    raise Exception(f"mysql restore failed: {stderr.decode()}")
        
        except FileNotFoundError:
            # Fallback: Execute SQL statements directly
            self._restore_database_python(sql_file)
    
    def _restore_database_python(self, sql_file):
        """Fallback method to restore database using Python"""
        try:
            connection = pymysql.connect(
                host=self.db_host,
                user=self.db_user,
                password=self.db_password,
                database=self.db_name,
                port=self.db_port
            )
            
            with open(sql_file, 'r') as f:
                sql_content = f.read()
            
            # Split by semicolon and execute each statement
            statements = sql_content.split(';')
            
            with connection.cursor() as cursor:
                for statement in statements:
                    statement = statement.strip()
                    if statement and not statement.startswith('--'):
                        try:
                            cursor.execute(statement)
                        except pymysql.Error as e:
                            # Skip errors for DROP TABLE IF EXISTS, etc.
                            if 'already exists' not in str(e):
                                print(f"[Restore] Warning: {e}")
            
            connection.commit()
            connection.close()
        
        except Exception as e:
            raise Exception(f"Python database restore failed: {e}")
    
    def list_backups(self):
        """List all available backups"""
        try:
            backups = execute_query(
                "SELECT * FROM system_backups ORDER BY backup_date DESC"
            )
            return backups
        except Exception as e:
            print(f"[List Backups] ERROR: {e}")
            return []
    
    def delete_backup(self, backup_id):
        """Delete a backup"""
        try:
            # Get backup file path
            backup = execute_query("SELECT backup_file_path FROM system_backups WHERE id = %s", (backup_id,))
            if not backup:
                return {'success': False, 'error': 'Backup not found'}
            
            # Delete file
            backup_file = backup[0]['backup_file_path']
            if os.path.exists(backup_file):
                os.remove(backup_file)
            
            # Delete record
            execute_update("DELETE FROM system_backups WHERE id = %s", (backup_id,))
            
            return {'success': True, 'message': 'Backup deleted'}
        except Exception as e:
            return {'success': False, 'error': str(e)}

# Global backup manager instance
backup_manager = BackupManager()
