import mysql.connector
from mysql.connector import pooling
import os
import threading

class CONNECTTOR_MYSQL():
    _pool = None
    _pool_lock = threading.Lock()

    def __init__(self):
        self.connect_mysql = mysql.connector
        ##############
       # self.host = 'yokpailin123.mysql.pythonanywhere-services.com'
       # self.user = 'yokpailin123'
       # self.password = '!@yo23#$kpaW@113ilin10.1'

        self.host = os.getenv("MYSQL_HOST", "localhost")
        self.user = os.getenv("MYSQL_USER", "root")
        self.password = os.getenv("MYSQL_PASSWORD", "devpass")
        self.port = int(os.getenv("MYSQL_PORT", "3307"))
        self.default_db = os.getenv("MYSQL_DB", "yokpailin123$default")
        ##############

    def MYSQL_EXCECUTE(self, database=None):
        database = database or self.default_db
        if self.__class__._pool is None:
            with self.__class__._pool_lock:
                if self.__class__._pool is None:
                    self.__class__._pool = pooling.MySQLConnectionPool(
                        pool_name=os.getenv("MYSQL_POOL_NAME", "dreamaker_pool"),
                        pool_size=int(os.getenv("MYSQL_POOL_SIZE", "10")),
                        pool_reset_session=True,
                        host=self.host,
                        user=self.user,
                        database=database,
                        port=self.port,
                        password=self.password,
                    )
        return self.__class__._pool.get_connection()

    def DB_CREATE_TABLE(self, name):
        self.mysqlconnect = mysql.connector.connect(
            host=self.host, user=self.user, port=self.port, password=self.password
        )
        sql = "CREATE DATABASE IF NOT EXISTS {0}".format(name)
        mycursor = self.mysqlconnect.cursor()
        mycursor.execute(sql)

    def connect(self, name):
        try:
            return self.MYSQL_EXCECUTE(name)
        except Exception as e:
            if 'Unknown database' in str(e):
                self.DB_CREATE_TABLE(name)  # หรือเมธอดสร้าง DB ของคุณ
                return self.MYSQL_EXCECUTE(name)

            # สำคัญ: ถ้าเป็น error อื่น (เช่น ต่อไม่ได้) ให้โยน error ออกไป
            raise
    def connect_bak(self, name):
        try:
            self.connect_db = self.MYSQL_EXCECUTE(name)
        except Exception as e:
            if 'Unknown database' in str(e):
                self.DB_CREATE(name)
                self.connect_db = self.MYSQL_EXCECUTE(name)
        return self.connect_db

    def DB_EXCECUTER(self, sql, params=None):
        conn = self.connect(self.default_db)
        cur = conn.cursor()
        try:
            cur.execute(sql, params or ())
            conn.commit()
            return cur.rowcount  # ✅ จำนวนแถวที่ insert/update/delete ได้ผล
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close() 

    def DB_INSERT_GET_ID(self, sql, params=None):
        """Execute an INSERT and return its auto-increment id."""
        conn = self.connect(self.default_db)
        cur = conn.cursor()
        try:
            cur.execute(sql, params or ())
            conn.commit()
            return cur.lastrowid
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()


    def DB_SELECT(self, sql, params=None):
        conn = self.connect(self.default_db)
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(sql, params or ())
            return cur.fetchall()
        finally:
            cur.close()
            conn.close()


    def DB_SELECT_FOR_MEM(self, sql):
        conn = self.connect(self.default_db)
        cur = conn.cursor()
        try:
            cur.execute(sql)
            return cur.fetchall()
        finally:
            cur.close()
            conn.close()
    def DB_SELECT_ONE(self, sql, params=None):
        conn = self.connect(self.default_db)
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(sql, params or ())
            return cur.fetchone()
        finally:
            cur.close()
            conn.close()
