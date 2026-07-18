# -*- coding: utf-8 -*-
"""
Created on Mon Jan  8 09:54:38 2024

@author: wc341
"""

from DBSQL import DBSQL
MyDBSQL = DBSQL()

USER_LIST = MyDBSQL.DB_SELECT("SELECT * FROM user")

for i in USER_LIST:
    if len(MyDBSQL.DB_SELECT("SELECT * FROM user WHERE user_username='{0}'".format(i['user_username']))) > 1:
        print(i)

