# -*- coding: utf-8 -*-
"""
Created on Mon Oct  3 20:54:00 2022

@author: BankWC
"""

######### DATABASE #########
from DBSQL import DBSQL
MyDBSQL = DBSQL()

import pandas as pd

filename = open('ThepExcel-Thailand-Tambon.xlsx' , 'rb')
df = pd.read_excel(filename, sheet_name='TambonDatabase', header=[0])

list_province = list()
list_province_c = list()

list_district = list()
list_district_c = list()

list_tambon = list()
list_tambon_c = list()

for i in range(len(df['ProvinceThai'])):
    
    
    if df['ProvinceThai'][i] not in list_province_c:
        # list_province.append([df['ProvinceID'][i],
        #                       df['ProvinceThai'][i],
        #                       df['ProvinceEng'][i]
        #                       ])
        # 
        
        MyDBSQL.INSERT_PROVINCE(str(df['ProvinceID'][i]), df['ProvinceThai'][i], df['ProvinceEng'][i])
        list_province_c.append(df['ProvinceThai'][i])
        
    if df['DistrictThaiShort'][i] not in list_district_c:
        # list_district.append([df['DistrictID'][i], df['DistrictThaiShort'][i],
        #                       df['DistrictEngShort'][i],df['PostCodeMain'][i],
        #                       df['ProvinceID'][i]
        #                       ])
        
        MyDBSQL.INSERT_DISTRICT(str(df['DistrictID'][i]), df['DistrictThaiShort'][i], df['DistrictEngShort'][i],
                                str(df['PostCodeMain'][i]), str(df['ProvinceID'][i]))
        list_district_c.append(df['DistrictThaiShort'][i])
        
    if df['TambonThai'][i] not in list_tambon_c:
        # list_tambon.append([df['TambonID'][i], df['TambonThaiShort'][i],
        #                       df['TambonEngShort'][i], df['ProvinceID'][i]
        #                       ])
        
        MyDBSQL.INSERT_TAMBON(str(df['TambonID'][i]), df['TambonThai'][i],
                              df['TambonEngShort'][i], str(df['DistrictID'][i]))
        list_tambon_c.append(df['TambonThai'][i])
        

        

