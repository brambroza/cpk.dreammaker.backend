# -*- coding: utf-8 -*-
"""
Created on Mon Jan 30 01:32:01 2023

@author: BankWC
"""

from flask import (
                   Blueprint,
                   request,
                   render_template,
                   redirect,
                   session
                   )

from DBSQL import DBSQL
MyDBSQL = DBSQL()

comments_app = Blueprint('comments_app', __name__)

####COMMENTS####
@comments_app.route('/comments')
def comments():
    if 'user_name' in session:
        # Product_list = MyDBSQL.GET_ALL_PRODUCT()
        return render_template('comments.html',page_num=8)
    
    else:
        return redirect('/login')