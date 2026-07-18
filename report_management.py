# -*- coding: utf-8 -*-
"""
Created on Mon Jan 30 01:33:41 2023

@author: BankWC
"""

import os
import os.path
import hashlib

from flask import (
                   Blueprint,
                   request,
                   render_template,
                   redirect,
                   session
                   )

from DBSQL import DBSQL
MyDBSQL = DBSQL()

report_app = Blueprint('report_app', __name__)

####REPORT####
@report_app.route('/report')
def report():
    if 'user_name' in session:
        # Product_list = MyDBSQL.GET_ALL_PRODUCT()
        return render_template('report.html',page_num=6)
    
    else:
        return redirect('/login')