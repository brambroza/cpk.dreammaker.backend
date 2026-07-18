from __future__ import annotations

######### ENV #########
# โหลด .env ก่อน import โมดูลอื่น เพราะ DBSQL / api_auth / blueprints อ่าน os.getenv ตอน import
import os
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

# from werkzeug.utils import secure_filename
# import os
# import sys
# import os.path
# import bcrypt
# import time
# import ast
# import json
import datetime
# import hashlib

# from docxtpl import DocxTemplate, InlineImage
# from docx2pdf import convert

######### Flask #########
from flask import (Flask, Blueprint, send_file, request, abort , jsonify,
                   render_template, url_for, redirect, session,
                   send_from_directory)
from flask_cors import CORS

######### DATABASE #########
from DBSQL import DBSQL
MyDBSQL = DBSQL()

######### APP ANOTHER SHEET #########
from login import login_app
from dashboard import dashboard_app
from car_management import car_app
from company_management import company_app
from branch_management import branch_app
from myprofile import myprofile_app
from user_management import user_app
from tire_management import tire_app
from comment_management import comments_app
from report_management import report_app
from stock import stock_app
from change_password import change_password_app
from brand_management import brand_app
from vehicle_maintenance import maintenance_app

app = Flask(__name__)
app.config.from_object(__name__)
app.permanent_session_lifetime = datetime.timedelta(minutes=90)
app.secret_key = "Xb!cyc~2%C?wdรหำสเทszc@Q#!ca(@#@%@#%)_+กนต++++@#====2=e#W_$_)#%POP@M!PFJ)ASFZCoไดยพว"
CORS(
    app,
    resources={
        r"/api/*": {"origins": "*"},
        r"/static/*": {"origins": "*"},
    },
    allow_headers=["Content-Type", "Authorization"],
    methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"]
)

@app.after_request
def add_cors_headers(response):
    if request.path.startswith("/static/"):
        response.headers["Access-Control-Allow-Origin"] = "*"
    return response

######### APP REGISTER #########
app.register_blueprint(login_app)
app.register_blueprint(dashboard_app)
app.register_blueprint(car_app)
app.register_blueprint(company_app)
app.register_blueprint(myprofile_app)
app.register_blueprint(user_app)
app.register_blueprint(tire_app)
app.register_blueprint(comments_app)
app.register_blueprint(report_app)
app.register_blueprint(branch_app)
app.register_blueprint(stock_app)
app.register_blueprint(change_password_app)
app.register_blueprint(brand_app)
app.register_blueprint(maintenance_app)


@app.route('/')
def index():
    if 'user_name' in session:

        return redirect('/dashboard')
    else:
        return redirect('/login')
