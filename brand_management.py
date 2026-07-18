# -*- coding: utf-8 -*-
"""
Created on Mon Jan 30 01:31:03 2023

@author: BankWC
"""

import os
import os.path

from flask import (
                   Blueprint,
                   request,
                   jsonify,
                   render_template,
                   redirect,
                   session
                   )

from DBSQL import DBSQL
MyDBSQL = DBSQL()

brand_app = Blueprint('brand_app', __name__)

####TIRE####
@brand_app.route('/brand_tire')
def brand_tire_f():
    if 'user_name' in session:
        TIRE_LIST_BRAND = MyDBSQL.GET_ALL_BRAND_TIRE()
        return render_template('brands.html',page_num=51,
                               TIRE_LIST_BRAND=TIRE_LIST_BRAND,
                               )
    
    else:
        return redirect('/login')
    
@brand_app.route('/brand_confirm_delete_tire', methods=['GET', 'POST'])
def brand_confirm_delete_tire():
    if 'user_name' in session:
        if request.method == 'GET':
            BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()
            return render_template('tire_add.html',page_num=5, BRAND_TIRE_list=BRAND_TIRE_list)
        elif request.method == 'POST':
            brand_tire_id = request.form['ids']
            
            sql_tire_stock = """DELETE FROM `brand_tire` WHERE brand_tire_id = '{0}';""".format(brand_tire_id)
            
            MyDBSQL.DB_EXCECUTER(sql_tire_stock)
            
            return jsonify(status='Success')
                
    else:
        return redirect('/login')
    
@brand_app.route('/brand_tire_add', methods=['GET', 'POST'])
def brand_tire_add():
    if 'user_name' in session:
        if request.method == 'GET':
            BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()
            return render_template('tire_add.html',page_num=5, BRAND_TIRE_list=BRAND_TIRE_list)
        elif request.method == 'POST':
            file_m = request.files
            
            count_e = MyDBSQL.GET_COUNT_SYS()['tire_id']
            tire_id = "TR%.7d" % (int(count_e) + 1)
            
            tire_brand = request.form['tire_brand']
            tire_size = request.form['tire_size']
            tire_identity = request.form['tire_identity']
            tire_dive = request.form['tire_dive']
            tire_price = request.form['tire_price']
            tire_generation = request.form['tire_generation']
            
            try:
                os.mkdir("static/images/tire/" + tire_id)
            except FileExistsError:
                pass
            
            #### CREATE IMAGE 1 ####
            
            if file_m['tire_pric1'].filename != '':
                tire_pric1 = file_m['tire_pric1'].filename
                file_m['tire_pric1'].save('static/images/tire/' + tire_id + '/' + tire_pric1)
            else:
                tire_pric1 = ''
                
            #### CREATE IMAGE 2 ####
            
            if file_m['tire_pric2'].filename != '':
                tire_pric2 = file_m['tire_pric2'].filename
                file_m['tire_pric2'].save('static/images/tire/' + tire_id + '/' + tire_pric2)
            else:
                tire_pric2 = ''
                
            #### CREATE IMAGE 3 ####
            
            if file_m['tire_pric3'].filename != '':
                tire_pric3 = file_m['tire_pric3'].filename
                file_m['tire_pric3'].save('static/images/tire/' + tire_id + '/' + tire_pric3)
            else:
                tire_pric3 = ''
                
            #### CREATE IMAGE MAG ####
            
            if file_m['tire_pric_m'].filename != '':
                tire_pric_m = file_m['tire_pric_m'].filename
                file_m['tire_pric_m'].save('static/images/tire/' + tire_id + '/' + tire_pric_m)
            else:
                tire_pric_m = ''
            
            MyDBSQL.INSERT_TIRE(tire_id, tire_brand, tire_size, tire_identity,
                tire_dive, tire_price, tire_pric1, tire_pric2, tire_pric3, tire_pric_m,
                tire_generation)
            
            sql_tire_stock = """INSERT INTO `tire_stock`
            (`tire_stock_id`,
            `tire_stock_company_id`,
            `tire_stock_amount`)
            VALUES
            ('{0}',
            '',
            '0');""".format(tire_id)
            
            MyDBSQL.DB_EXCECUTER(sql_tire_stock)
            
            MyDBSQL.UPDATE_COUNT_SYS('tire_id', int(count_e) + 1)
            
            return redirect('/tire_stock')
                
    else:
        return redirect('/login')
    
@brand_app.route('/brand_detail', methods=['GET', 'POST'])
def brand_detail():
    if 'user_name' in session:
        if request.method == 'GET':
            tire_id = request.args.get('tire_id', '?', str)
            
            BRAND_TIRE_list = MyDBSQL.GET_ALL_BRAND_TIRE()
            TIRE_DATA = MyDBSQL.GET_TIRE_BY_ID(tire_id)[0]
            
            return render_template('tire_detail.html',page_num=5, BRAND_TIRE_list=BRAND_TIRE_list,
                                   TIRE_DATA=TIRE_DATA)
        elif request.method == 'POST':
            file_m = request.files
            tire_id = request.form['tire_id']
            
            TIRE_DATA = MyDBSQL.GET_TIRE_BY_ID(tire_id)[0]
            
            tire_brand = request.form['tire_brand']
            tire_size = request.form['tire_size']
            tire_identity = request.form['tire_identity']
            tire_dive = request.form['tire_dive']
            tire_price = request.form['tire_price']
            tire_generation = request.form['tire_generation']
            
            try:
                os.mkdir("static/images/tire/" + tire_id)
            except FileExistsError:
                pass
            
            #### CREATE IMAGE 1 ####
            
            if file_m['tire_pric1'].filename != '':
                tire_pric1 = file_m['tire_pric1'].filename
                file_m['tire_pric1'].save('static/images/tire/' + tire_id + '/' + tire_pric1)
            else:
                tire_pric1 = TIRE_DATA['tire_pric1']
                
            #### CREATE IMAGE 2 ####
            
            if file_m['tire_pric2'].filename != '':
                tire_pric2 = file_m['tire_pric2'].filename
                file_m['tire_pric2'].save('static/images/tire/' + tire_id + '/' + tire_pric2)
            else:
                tire_pric2 = TIRE_DATA['tire_pric2']
                
            #### CREATE IMAGE 3 ####
            
            if file_m['tire_pric3'].filename != '':
                tire_pric3 = file_m['tire_pric3'].filename
                file_m['tire_pric3'].save('static/images/tire/' + tire_id + '/' + tire_pric3)
            else:
                tire_pric3 = TIRE_DATA['tire_pric3']
                
            #### CREATE IMAGE MAG ####
            
            if file_m['tire_pric_m'].filename != '':
                tire_pric_m = file_m['tire_pric_m'].filename
                file_m['tire_pric_m'].save('static/images/tire/' + tire_id + '/' + tire_pric_m)
            else:
                tire_pric_m = TIRE_DATA['tire_pric_m']
            
            MyDBSQL.UPDATE_TIRE(tire_id, tire_brand, tire_size, tire_identity,
                tire_dive, tire_price, tire_pric1,
                tire_pric2, tire_pric3, tire_pric_m, tire_generation)
            
            return redirect('/tire_detail?tire_id=' + tire_id)
                
    else:
        return redirect('/login')
