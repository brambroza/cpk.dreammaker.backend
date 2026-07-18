import os
import os.path

from flask import (
                   Blueprint,
                   request,
                   render_template,
                   redirect,
                   session
                   )

from DBSQL import DBSQL
MyDBSQL = DBSQL()

branch_app = Blueprint('branch_app', __name__)

###BRANCH###
@branch_app.route('/branch', methods=['GET', 'POST'])
def branch():
    if 'user_name' in session:
        if request.method == 'GET':
            company_id = request.args.get('company_id')
            Branch_list = MyDBSQL.GET_BRANCH_BY_CID(company_id)
            return render_template('branch.html',page_num=3, Branch_list=Branch_list, company_id=company_id)
        elif request.method == 'POST':
            pass
    else:
        return redirect('/login')
    
@branch_app.route('/branch_add', methods=['GET', 'POST'])
def branch_add():
    if 'user_name' in session:
        if request.method == 'GET':
            company_id = request.args.get('company_id')
            Tambon_list = MyDBSQL.GET_ALL_TAMBON()
            District_list = MyDBSQL.GET_ALL_DISTRICT()
            Province_list = MyDBSQL.GET_ALL_PROVINCE()
            Postcode_list = list()
            for i in District_list:
                Postcode_list.append(i['District_postcode'])
                
            return render_template('branch_add.html',page_num=3,
                                   Province_list=Province_list,
                                   District_list=District_list,
                                   Tambon_list=Tambon_list,
                                   Postcode_list=Postcode_list,
                                   company_id=company_id)
        
        elif request.method == 'POST':
            file_m = request.files
            form_data = request.form
            
            count_c = MyDBSQL.GET_COUNT_SYS()['branch_id']
            
            list_keys_variable_company = ['branch_name', 'branch_address', 'branch_company_id']
            
            
            branch_id = "BRCH%.7d" % (int(count_c) + 1)
            dict_re = dict()
            
            dict_re['branch_id'] = branch_id

            #### COMPANY ####
            for i in list_keys_variable_company:
                dict_re[i] = form_data[i]

            #### CREATE MAP IMAGE ####
            try:
                os.mkdir("static/images/company/" +  dict_re['branch_company_id'])
            except FileExistsError:
                pass
            
            try:
                os.mkdir("static/images/company/" +  dict_re['branch_company_id'] + "/map" )
            except FileExistsError:
                pass
            
            try:
                os.mkdir("static/images/company/" +  dict_re['branch_company_id'] + "/map/" + dict_re['branch_id'])
            except FileExistsError:
                pass
            
            if file_m['branch_company_map'].filename != '':
                dict_re['branch_company_map'] = file_m['branch_company_map'].filename
                file_m['branch_company_map'].save("static/images/company/" +  dict_re['branch_company_id'] + "/map/" + dict_re['branch_id'] + '/' + dict_re['branch_company_map'])
            else:
                dict_re['branch_company_map'] = ''
                
            MyDBSQL.INSERT_BRANCH(dict_re['branch_id'], dict_re['branch_name'],
                                  dict_re['branch_address'], dict_re['branch_company_id'],
                                  dict_re['branch_company_map'])
            
            MyDBSQL.UPDATE_COUNT_SYS('branch_id', int(count_c) + 1)
            
            return redirect('/branch?company_id=' + dict_re['branch_company_id']) 

    else:
        return redirect('/login')
    
    
@branch_app.route('/branch_detail', methods=['GET', 'POST'])
def branch_detail():
    if 'user_name' in session:
        if request.method == 'GET':
            branch_id = request.args.get('branch_id', '?', str)
            
            BRANCH_DATA = MyDBSQL.DB_SELECT("""SELECT * FROM branch
                                               JOIN company ON branch.branch_company_id = company.company_id
                                               WHERE branch_id='{0}'""".format(branch_id))[0]
            
            Tambon_list = MyDBSQL.GET_ALL_TAMBON()
            District_list = MyDBSQL.GET_ALL_DISTRICT()
            Province_list = MyDBSQL.GET_ALL_PROVINCE()
            Postcode_list = list()
            for i in District_list:
                Postcode_list.append(i['District_postcode'])
                
            return render_template('branch_detail.html',page_num=3,
                                   Province_list=Province_list,
                                   District_list=District_list,
                                   Tambon_list=Tambon_list,
                                   Postcode_list=Postcode_list, BRANCH_DATA=BRANCH_DATA)
        
        elif request.method == 'POST':
            file_m = request.files
            form_data = request.form

            list_keys_variable_company = ['company_name', 'company_brach', 'company_number',
                              'company_total_value', 'company_latitude', 'company_longtitude','customer_address',
                              'company_phone_number',
                              'company_email', 'company_website', 'company_authority', 'company_authority_phone',
                              'company_purchaser', 'company_purchaser_phone', 'company_accounter', 'company_accounter_phone']
            
            
            company_id = form_data['company_id']
            dict_re = dict()
            
            dict_re['company_id'] = company_id

            
            #### COMPANY ####
            MyDBSQL.UPDATE_BRANCH(dict_re['company_id'], dict_re['company_name'],
                                dict_re['company_brach'], dict_re['company_number'],
                                dict_re['company_total_value'], dict_re['company_latitude'],
                                dict_re['company_longtitude'], dict_re['company_pic_profile'],
                                dict_re['company_pic_map'], dict_re['customer_address'],
                                dict_re['company_phone_number'] ,dict_re['company_email'],
                                dict_re['company_website'], dict_re['company_authority'],
                                dict_re['company_purchaser'], dict_re['company_purchaser_phone'],
                                dict_re['company_accounter'], dict_re['company_accounter_phone'])
            
            return redirect('/company_detail?company_id=' + company_id) 

    else:
        return redirect('/login')