# -*- coding: utf-8 -*-
"""
Created on Fri Aug 25 13:39:51 2023

@author: wc341
"""

from DBSQL import DBSQL
MyDBSQL = DBSQL()

car_check_log = MyDBSQL.DB_SELECT("SELECT * FROM car_check_log;")

for i in car_check_log:
    car_check_log_id_e = MyDBSQL.GET_COUNT_SYS()['car_check_log_id']
    car_check_log_id = "CARLOG%.10d" % (int(car_check_log_id_e) + 1)
    
    sql = """UPDATE `car_check_log` SET 
             `car_check_log_id` = '{0}'
             WHERE 
             car_check_log_check_date = '{1}'
          """.format(car_check_log_id, i['car_check_log_check_date'])
    
    MyDBSQL.DB_EXCECUTER(sql)
    
    MyDBSQL.UPDATE_COUNT_SYS('car_check_log_id', int(car_check_log_id_e) + 1)
