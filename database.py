import pymysql
from config import Config
from contextlib import contextmanager

class DatabaseConnection:
    """Database connection manager"""
    
    def __init__(self):
        self.host = Config.DB_HOST
        self.user = Config.DB_USER
        self.password = Config.DB_PASSWORD
        self.database = Config.DB_NAME
        self.port = Config.DB_PORT
    
    def get_connection(self):
        """Get a new database connection"""
        try:
            connection = pymysql.connect(
                host=self.host,
                user=self.user,
                password=self.password,
                database=self.database,
                port=self.port,
                charset='utf8mb4',
                cursorclass=pymysql.cursors.DictCursor
            )
            return connection
        except pymysql.Error as e:
            print(f"Database connection error: {e}")
            raise
    
    @contextmanager
    def get_db(self):
        """Context manager for database connections"""
        connection = None
        try:
            connection = self.get_connection()
            yield connection
            connection.commit()
        except Exception as e:
            if connection:
                connection.rollback()
            print(f"Database error: {e}")
            raise
        finally:
            if connection:
                connection.close()

# Global database instance
db = DatabaseConnection()

def execute_query(query, params=None):
    """Execute a query and return results"""
    with db.get_db() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, params or ())
            return cursor.fetchall()

def execute_update(query, params=None):
    """Execute an update/insert/delete query"""
    with db.get_db() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, params or ())
            return cursor.rowcount

def execute_insert(query, params=None):
    """Execute an insert query and return inserted ID"""
    with db.get_db() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, params or ())
            return cursor.lastrowid
