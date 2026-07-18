import mysql.connector

class CONNECTTOR_MYSQL():
    def __init__(self):
        self.connect_mysql = mysql.connector
        ##############
        self.host = 'yokpailin123.mysql.pythonanywhere-services.com'
        self.user = 'yokpailin123'
        self.password = '!@yo23#$kpaW@113ilin10.1'
        ##############

    def MYSQL_EXCECUTE(self, database=None):
        connection = mysql.connector.connect(
                        host=self.host,
                        user=self.user,
                        database=database,
                        password=self.password)

        return connection

    def DB_CREATE_TABLE(self, name):
        self.mysqlconnect = self.MYSQL_EXCECUTE()
        sql = "CREATE DATABASE IF NOT EXISTS {0}".format(name)
        mycursor = self.mysqlconnect.cursor()
        mycursor.execute(sql)

    def connect(self, name):
        try:
            self.connect_db = self.MYSQL_EXCECUTE(name)
        except Exception as e:
            if 'Unknown database' in str(e):
                self.DB_CREATE(name)
                self.connect_db = self.MYSQL_EXCECUTE(name)
        return self.connect_db

    def DB_EXCECUTER(self, sql):
        conn = self.connect('yokpailin123$default')
        cur = conn.cursor()
        result = cur.execute(sql)
        conn.commit()
        cur.close()
        conn.close()

        return result

    def DB_SELECT(self, sql):
        conn = self.connect('yokpailin123$default')
        cur = conn.cursor(dictionary=True)
        cur.execute(sql)
        return cur.fetchall()

    def DB_SELECT_FOR_MEM(self, sql):
        conn = self.connect('yokpailin123$default')
        cur = conn.cursor()
        cur.execute(sql)
        return cur.fetchall()