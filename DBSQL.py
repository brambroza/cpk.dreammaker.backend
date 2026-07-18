from DBSQL_CONNECT import CONNECTTOR_MYSQL

class DBSQL(CONNECTTOR_MYSQL):

    def DB_INSERT(self, sql):
        result = self.DB_EXCECUTER(sql)
        return result

    def DB_UPDATE(self, sql):
        result = self.DB_EXCECUTER(sql)
        return result

    def DB_DELETE(self, sql):
        result = self.DB_EXCECUTER(sql)
        return result

    def SELECT_ADMIN_SYSTEM(self):
        sql = """ SELECT * FROM setting_system_admin;"""
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def SELECT_USER(self, user_id):
        sql = """ SELECT * FROM user WHERE `user_id`='{0}';""".format(user_id)
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e


    def GET_DESCRIBE_TABLE(self, table_name):

        sql = "DESCRIBE {0};".format(table_name)

        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def GET_ALL_USER_MEMBER(self):
        sql = """ SELECT * FROM user;"""
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def GET_ALL_CUSTOMER(self):
        sql = """ SELECT * FROM customer"""
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def GET_ALL_ROLE(self):
        sql = """ SELECT * FROM role"""
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def GET_ALL_PROVINCE(self):
        sql = """ SELECT * FROM province"""
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def GET_ALL_TAMBON(self):
        sql = """ SELECT * FROM tambon"""
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e



    def GET_ALL_DISTRICT(self):
        sql = """ SELECT * FROM district"""
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def INSERT_DISTRICT(self, District_id, District_name, District_eng, District_postcode, District_provinceid):

        sql = """ INSERT INTO `district`
        (`District_id`, `District_name`, `District_eng`, `District_postcode`, `District_provinceid`)
        VALUES
        ('{0}', '{1}', '{2}', '{3}', '{4}');

        """.format(District_id, District_name, District_eng, District_postcode, District_provinceid)

        try:
            self.DB_EXCECUTER(sql)
            return 'Success'
        except Exception as e:
            return e

    def INSERT_PROVINCE(self, Province_id, Province_name, Province_Eng):

        sql = """ INSERT INTO `province`
        (`Province_id`, `Province_name`, `Province_Eng`)
        VALUES
        ('{0}', '{1}', '{2}');

        """.format(Province_id, Province_name, Province_Eng)

        try:
            self.DB_EXCECUTER(sql)
            return 'Success'
        except Exception as e:
            return e

    def INSERT_TAMBON(self, Tambon_id, Tambon_name, Tambon_engshort, Tambon_districtid):

        sql = """ INSERT INTO `tambon`
        (`Tambon_id`, `Tambon_name`, `Tambon_engshort`, `Tambon_districtid`)
        VALUES
        ('{0}', '{1}', '{2}', '{3}');

        """.format(Tambon_id, Tambon_name, Tambon_engshort, Tambon_districtid)

        try:
            self.DB_EXCECUTER(sql)
            return 'Success'
        except Exception as e:
            return e

    def GET_COUNT_SYS(self):

        sql = """SELECT * FROM count_system;"""

        try:
            result = self.DB_SELECT(sql)
            return result[0]
        except Exception as e:
            return e

    def UPDATE_COUNT_SYS(self, varia_x, new_count):

        sql = """
        UPDATE `count_system`
        SET
        `{0}` = '{1}'

        """.format(varia_x, new_count)

        try:
            self.DB_EXCECUTER(sql)
            return 'Success'
        except Exception as e:
            return e

    #### USER ####

    def GET_ALL_USER_OFFICE(self):
        sql = """ SELECT * FROM user WHERE user_role='R0002'"""
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def GET_ALL_USER_COMPANY_ADMIN(self):
        sql = """ SELECT * FROM user WHERE user_role='R0003'"""
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def GET_ALL_USER_IN_COMPANY(self):
        sql = """ SELECT * FROM user WHERE user_role='R0004'"""
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def INSERT_USER(self, user_id, user_username, user_password, user_firstname, user_lastname,
                 user_role, user_phone, user_pic, user_commission):

        sql = """INSERT INTO `user`
                (`user_id`, `user_username`, `user_password`, `user_firstname`,
                 `user_lastname`, `user_role`, `user_phone`, `user_pic`, `user_commission`)
                VALUES
                ('{0}', '{1}', '{2}', '{3}', '{4}', '{5}', '{6}', '{7}', '{8}');
                """.format(user_id, user_username, user_password, user_firstname, user_lastname,
                 user_role, user_phone, user_pic, user_commission)

        try:
            self.DB_EXCECUTER(sql)
            return 'Success'
        except Exception as e:
            return e

    #### COMPANY ####

    def GET_ALL_COMPANY(self):
        sql = """ SELECT * FROM company"""
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def GET_COMPANY_BY_COMPANY_ID(self, company_id):
        sql = """ SELECT * FROM company WHERE company_id='{0}'""".format(company_id)
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def GET_COMPANY_BY_USER_ID(self, company_username_id):
        sql = """ SELECT * FROM company WHERE company_username_id='{0}'""".format(company_username_id)
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def INSERT_COMPANY(self,company_id, company_name, company_brach, company_number,
            company_total_value, company_latitude, company_longtitude, company_pic_profile,
            company_pic_map, customer_address, company_phone_number, company_email,
            company_website, company_authority, company_purchaser,
            company_purchaser_phone, company_accounter, company_accounter_phone, company_username_id,
            company_user_salse_provider):

        sql = """INSERT INTO `company`
            (`company_id`, `company_name`, `company_brach`, `company_number`,
             `company_total_value`, `company_latitude`, `company_longtitude`, `company_pic_profile`,
             `company_pic_map`, `customer_address`, `company_phone_number`, `company_email`,
             `company_website`, `company_authority`, `company_purchaser`,
             `company_purchaser_phone`, `company_accounter`, `company_accounter_phone`, `company_username_id`,
             `company_status`, `company_user_salse_provider`)
            VALUES
            ('{0}', '{1}', '{2}', '{3}',
             '{4}', '{5}', '{6}', '{7}',
             '{8}', '{9}', '{10}', '{11}',
             '{12}', '{13}', '{15}',
             '{16}', '{17}', '{18}', '{19}', '{20}', '{21}');

            """.format(company_id, company_name, company_brach, company_number,
            company_total_value, company_latitude, company_longtitude, company_pic_profile,
            company_pic_map, customer_address, company_phone_number, company_email,
            company_website, company_authority, '', company_purchaser,
            company_purchaser_phone, company_accounter, company_accounter_phone, company_username_id,
            'Active', company_user_salse_provider)

        try:
            self.DB_EXCECUTER(sql)
            return 'Success'
        except Exception as e:
            return e

    def UPDATE_COMPANY(self, company_id, company_name, company_brach, company_number,
            company_total_value, company_latitude, company_longtitude, company_pic_profile,
            company_pic_map, customer_address, company_phone_number, company_email,
            company_website, company_authority, company_purchaser,
            company_purchaser_phone, company_accounter, company_accounter_phone,
            company_user_salse_provider):

        sql = """UPDATE `company` SET
                `company_name` = '{1}',
                `company_brach` = '{2}',
                `company_number` = '{3}',
                `company_total_value` = '{4}',
                `company_latitude` = '{5}',
                `company_longtitude` = '{6}',
                `company_pic_profile` = '{7}',
                `company_pic_map` = '{8}',
                `customer_address` = '{9}',
                `company_phone_number` = '{10}',
                `company_email` = '{11}',
                `company_website` = '{12}',
                `company_authority` = '{13}',
                `company_purchaser` = '{14}',
                `company_purchaser_phone` = '{15}',
                `company_accounter` = '{16}',
                `company_accounter_phone` = '{17}',
                `company_user_salse_provider` = '{18}'
                WHERE
                `company_id` = '{0}';

        """.format(company_id, company_name, company_brach, company_number,
            company_total_value, company_latitude, company_longtitude, company_pic_profile,
            company_pic_map, customer_address, company_phone_number, company_email,
            company_website, company_authority, company_purchaser,
            company_purchaser_phone, company_accounter, company_accounter_phone,
            company_user_salse_provider)

        self.DB_EXCECUTER(sql)
        return 'Success'

    #### TIRE #####
    def GET_TIRE_BY_ID(self, tire_id):
        sql = """ SELECT * FROM tire WHERE tire_id='{0}'""".format(tire_id)
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def GET_ALL_TIRE(self):
        sql = """ SELECT * FROM tire"""
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def INSERT_TIRE(self, tire_id, tire_brand, tire_size, tire_identity,
                tire_dive, tire_price, tire_pric1, tire_pric2, tire_pric3, tire_pric_m,
                tire_generation):

        sql = """INSERT INTO `tire`
                (`tire_id`, `tire_brand`, `tire_size`, `tire_identity`,
                 `tire_dive`, `tire_price`, `tire_pric1`, `tire_pric2`, `tire_pric3`, `tire_pric_m`,
                 `tire_generation`)
                VALUES
                ('{0}', '{1}', '{2}', '{3}', '{4}', '{5}',
                 '{6}', '{7}', '{8}', '{9}', '{10}');
                """.format(tire_id, tire_brand, tire_size, tire_identity,
                tire_dive, tire_price, tire_pric1, tire_pric2, tire_pric3, tire_pric_m,
                tire_generation)

        self.DB_EXCECUTER(sql)
        return 'Success'

    def UPDATE_TIRE(self, tire_id, tire_brand, tire_size, tire_identity,
                tire_dive, tire_price, tire_pric1,
                tire_pric2, tire_pric3, tire_pric_m, tire_generation):

        sql = """UPDATE `tire` SET
                `tire_brand` = '{1}',
                `tire_size` = '{2}',
                `tire_identity` = '{3}',
                `tire_dive` = '{4}',
                `tire_price` = '{5}',
                `tire_pric1` = '{6}',
                `tire_pric2` = '{7}',
                `tire_pric3` = '{8}',
                `tire_pric_m` = '{9}',
                `tire_generation` = '{10}'
                WHERE
                `tire_id` = '{0}'

        """.format(tire_id, tire_brand, tire_size, tire_identity,
                tire_dive, tire_price, tire_pric1,
                tire_pric2, tire_pric3, tire_pric_m, tire_generation)

        self.DB_EXCECUTER(sql)
        return 'Success'

    #### BRAND TIRE #####
    def GET_BRAND_TIRE_BY_ID(self, tire_id):
        sql = """ SELECT * FROM brand_tire WHERE brand_tire_id='{0}'""".format(tire_id)
        try:
            return self.DB_SELECT(sql)
        except Exception as e:
            return e

    def GET_ALL_BRAND_TIRE(self):
        sql = """ SELECT * FROM brand_tire;"""
        return self.DB_SELECT(sql)

    def INSERT_BRAND_TIRE(self, brand_tire_id, brand_tire_name):

        sql = """INSERT INTO `brand_tire`
                (`brand_tire_id`, `brand_tire_name`)
                VALUES
                ('{0}', '{1}');
                """.format(brand_tire_id, brand_tire_name)

        self.DB_EXCECUTER(sql)
        return 'Success'

    def UPDATE_BRAND_TIRE(self, brand_tire_id, brand_tire_name):

        sql = """UPDATE `brand_tire` SET
                `brand_tire_name` = '{1}'
                WHERE
                `brand_tire_id` = '{0}'

        """.format(brand_tire_id, brand_tire_name)

        self.DB_EXCECUTER(sql)
        return 'Success'

    #### CAR #####
    def GET_CAR_BY_ID(self, car_id):
        sql = """ SELECT * FROM car WHERE car_id='{0}'""".format(car_id)
        return self.DB_SELECT(sql)

    def GET_CAR_BY_COMPANY_ID(self, car_company):
        sql = """ SELECT * FROM car WHERE car_company='{0}'""".format(car_company)
        return self.DB_SELECT(sql)

    def GET_ALL_CAR(self):
        sql = """ SELECT * FROM car"""
        return self.DB_SELECT(sql)

    def GET_BRAND_CAR_BY_ID(self, brand_car_id):
        sql = """ SELECT * FROM brand_car WHERE brand_car_id='{0}'""".format(brand_car_id)
        return self.DB_SELECT(sql)

    def GET_ALL_BRAND_CAR(self):
        sql = """ SELECT * FROM brand_car"""
        return self.DB_SELECT(sql)

    def INSERT_BRAND_CAR(self, brand_car_id, brand_car_name):

        sql = """INSERT INTO `brand_car`
                (`brand_car_id`, `brand_car_name`)
                VALUES
                ('{0}', '{1}');""".format(brand_car_id, brand_car_name)

        self.DB_EXCECUTER(sql)
        return 'Success'

    def INSERT_CAR(self, car_id, car_company, car_brand, car_registration_number, car_number,
            car_driver, car_phone, car_type, car_mile, car_registration_date, car_pic_profile1,
            car_pic_profile2, car_pic_profile3):

        sql = """INSERT INTO `car`
            (`car_id`, `car_company`, `car_brand`, `car_registration_number`, `car_number`,
             `car_driver`, `car_phone`, `car_type`, `car_mile`, `car_registration_date`,
             `car_pic_profile1`, `car_pic_profile2`, `car_pic_profile3`, `car_status`)
            VALUES
            ('{0}', '{1}', '{2}', '{3}', '{4}', '{5}', '{6}', '{7}',
             '{8}', '{9}', '{10}', '{11}', '{12}', '{13}');
            """.format(car_id, car_company, car_brand, car_registration_number, car_number,
            car_driver, car_phone, car_type, car_mile, car_registration_date, car_pic_profile1,
            car_pic_profile2, car_pic_profile3, 'Active')

        self.DB_EXCECUTER(sql)
        return 'Success'

    def UPDATE_CAR(self, car_id, car_company, car_brand, car_registration_number, car_number,
            car_driver, car_phone, car_type, car_mile, car_registration_date, car_pic_profile1,
            car_pic_profile2, car_pic_profile3):

        sql = """UPDATE `car` SET
                `car_company` = '{1}',
                `car_brand` = '{2}',
                `car_registration_number` = '{3}',
                `car_number` = '{4}',
                `car_driver` = '{5}',
                `car_phone` = '{6}',
                `car_type` = '{7}',
                `car_mile` = '{8}',
                `car_registration_date` = '{9}',
                `car_pic_profile1` = '{10}',
                `car_pic_profile2` = '{11}',
                `car_pic_profile3` = '{12}'
                WHERE
                `car_id` = '{0}';

        """.format(car_id, car_company, car_brand, car_registration_number, car_number,
            car_driver, car_phone, car_type, car_mile, car_registration_date, car_pic_profile1,
            car_pic_profile2, car_pic_profile3)

        self.DB_EXCECUTER(sql)
        return 'Success'

    ##### CAR LOG ####
    def GET_CAR_LOG_BY_CAR_ID(self, car_id):
        sql = """ SELECT * FROM car_log WHERE car_log_car_id='{0}'""".format(car_id)
        return self.DB_SELECT(sql)

    def INSERT_CAR_LOG(self, car_log_id, car_log_car_id,
                car_log_car_last_mile, car_log_car_last_date,
                car_log_car_tire_check):

        sql = """INSERT INTO `car_log`
                (`car_log_id`, `car_log_car_id`, `car_log_car_last_mile`,
                 `car_log_car_last_date`, `car_log_car_tire_check`)
                VALUES
                ('{0}', '{1}', '{2}', '{3}', "{4}");""".format(car_log_id, car_log_car_id,
                car_log_car_last_mile, car_log_car_last_date, car_log_car_tire_check)

        self.DB_EXCECUTER(sql)
        return 'Success'

    def UPDATE_CAR_LOG(self, car_log_id, car_log_car_id,
                car_log_car_last_mile, car_log_car_last_date):

        sql = """UPDATE `car_log` SET
                `car_log_car_id` = '{1}'
                `car_log_car_last_mile` = '{2}'
                `car_log_car_last_date` = '{3}'
                WHERE
                `car_log_id` = '{0}'

        """.format(car_log_id, car_log_car_id,
                car_log_car_last_mile, car_log_car_last_date)

        self.DB_EXCECUTER(sql)
        return 'Success'

    ##### CAR LOG ####
    def GET_BRANCH_BY_CID(self, company_id):
        sql = """ SELECT * FROM branch WHERE branch_company_id='{0}'""".format(company_id)
        return self.DB_SELECT(sql)

    def GET_BRANCH_BY_BID(self, b_id):
        sql = """ SELECT * FROM branch WHERE branch_id='{0}'""".format(b_id)
        return self.DB_SELECT(sql)

    def INSERT_BRANCH(self, branch_id, branch_name, branch_address,
                      branch_company_id, branch_company_map):

        sql = """INSERT INTO `branch`
        (`branch_id`, `branch_name`, `branch_address`,
         `branch_company_id`, `branch_company_map`)
        VALUES
        ('{0}', '{1}', '{2}', '{3}', '{4}');""".format(branch_id,
        branch_name, branch_address, branch_company_id, branch_company_map)

        self.DB_EXCECUTER(sql)
        return 'Success'



    def UPDATE_BRANCH(self, branch_id, branch_name, branch_address,
                      branch_company_id, branch_company_map):

        sql = """UPDATE `branch` SET
                `branch_name` = '{1}',
                `branch_address` = '{2}',
                `branch_company_id` = '{3}',
                `branch_company_map` = '{4}'
                WHERE
                `branch_id` = '{0}'

                """.format(branch_id,branch_name,
        branch_address, branch_company_id, branch_company_map)

        self.DB_EXCECUTER(sql)
        return 'Success'

    ##### CAR CHECK LOG #####
    def GET_CHECK_LOG_BY_CID(self, car_id):
        sql = """ SELECT * FROM car_check_log WHERE car_check_log_car_id='{0}'""".format(car_id)
        return self.DB_SELECT(sql)

    def INSERT_CHECK_LOG(self, car_check_log_car_id, car_check_log_check_tire,
    car_check_log_check_date, car_check_log_check_distance):

        sql = """INSERT INTO `car_check_log`
        (`car_check_log_car_id`, `car_check_log_check_tire`, `car_check_log_check_date`,
         `car_check_log_check_distance`)
        VALUES
        ('{0}', "{1}", '{2}', '{3}');""".format(car_check_log_car_id, car_check_log_check_tire,
        car_check_log_check_date, car_check_log_check_distance)

        self.DB_EXCECUTER(sql)
        return 'Success'

    ##### STOCK #####

    def UPDATE_STOCK(self, tire_stock_id, tire_stock_amount, tire_stock_company_id=None):
        company_where = ""
        if tire_stock_company_id:
            company_where = " AND `tire_stock_company_id` = '{0}'".format(tire_stock_company_id)

        sql = """UPDATE `tire_stock` SET
                `tire_stock_amount` = '{1}'
                WHERE
                `tire_stock_id` = '{0}'
                {2}

                """.format(tire_stock_id, tire_stock_amount, company_where)

        self.DB_EXCECUTER(sql)
        return 'Success'

    ##### STOCK LOG #####
    def GET_STOCK_LOG_BY_CID(self, tire_stock_log_id):
        sql = """ SELECT * FROM tire_stock_log WHERE tire_stock_log_id='{0}'""".format(tire_stock_log_id)
        return self.DB_SELECT(sql)

    def INSERT_STOCK_LOG(self, tire_stock_log_id, tire_stock_log_createtimestamp,
    tire_stock_log_method, tire_stock_log_amount):

        sql = """INSERT INTO `tire_stock_log`
        (`tire_stock_log_id`, `tire_stock_log_createtimestamp`, `tire_stock_log_method`, `tire_stock_log_amount`)
        VALUES
        ('{0}', '{1}', '{2}', '{3}');""".format(tire_stock_log_id, tire_stock_log_createtimestamp,
        tire_stock_log_method, tire_stock_log_amount)

        self.DB_EXCECUTER(sql)
        return 'Success'


def CREATE_INSERT(w):
    MyDBSQL = DBSQL()
    x = 0
    tablename = w
    text = '''"""INSERT INTO `''' + tablename + '''` \n('''
    input_text = ""
    variables = ""
    ss = MyDBSQL.GET_DESCRIBE_TABLE(tablename)
    for i in ss:
        if x == len(ss) - 1:
            text += '`' + i['Field'] + '`'
            input_text += "'{" + str(x) + "}'"
            variables += i['Field']
        else:
            text += '`' + i['Field'] + '`, '
            input_text += "'{" + str(x) + "}', "
            variables += i['Field'] + ", "
        # print('`' + i['Field'] + '`' + ' = ' + "'{" + str(x) + "}'")
        x += 1

    text += ")\nVALUES\n("
    text += input_text + ''');""".format(''' + variables + ''')'''
    print(text)

def CREATE_LIST_KEYS(w):
    tablename = w

    MyDBSQL = DBSQL()
    x = 0
    text = "["
    ss = MyDBSQL.GET_DESCRIBE_TABLE(tablename)
    for i in ss:
        if x == len(ss) - 1:
            text += "'" + i['Field'] + "'"
        else:
            text += "'" + i['Field'] + "', "
        x += 1

    text += "]"
    print(text)

def CREATE_LIST_VARIABLE(w):
    tablename = w

    MyDBSQL = DBSQL()
    x = 0
    text = ""
    ss = MyDBSQL.GET_DESCRIBE_TABLE(tablename)
    for i in ss:
        text += "" + i['Field'] + " = request.form['"+ i['Field'] +"']\n"
        x += 1

    text += ""
    print(text)

def CREATE_UPDATE(w):
    MyDBSQL = DBSQL()
    x = 0
    tablename = w
    text = "UPDATE `" + tablename + "` SET \n"
    ss = MyDBSQL.GET_DESCRIBE_TABLE(tablename)
    for i in ss:
        text += '`' + i['Field'] + '`' + ' = ' + "'{" + str(x) + "}'\n"
        # print('`' + i['Field'] + '`' + ' = ' + "'{" + str(x) + "}'")
        x += 1

    print(text)

# CREATE_INSERT('user')
# CREATE_UPDATE('user')
# CREATE_LIST_KEYS('branch')
# CREATE_LIST_VARIABLE('car')
