# -*- coding: utf-8 -*-
"""
Created on Fri Jul  7 23:52:13 2023

@author: wc341
"""
######### DATABASE #########
from DBSQL import DBSQL
MyDBSQL = DBSQL()

tambon = MyDBSQL.DB_SELECT("SELECT * FROM tambon;")
print('tambon', len(tambon))

province = MyDBSQL.DB_SELECT("SELECT * FROM province;")
print('province', len(province))

district = MyDBSQL.DB_SELECT("SELECT * FROM district;")
print('district', len(district))