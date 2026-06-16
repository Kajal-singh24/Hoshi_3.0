import pymysql

PASSWORD_HASH = '$2b$12$yVMRf3gCk/Qx2J56ASyCQuQ6u8Hap.wrD2iHWZPe18PsUepU1/7qO'

accounts = [
    {"user_id": 1, "username": "test-admin", "email": "test-admin@neuralit.com", "phone": "9999999991"},
    {"user_id": 2, "username": "test-general", "email": "test-general@neuralit.com", "phone": "9999999992"},
    {"user_id": 3, "username": "test-manager", "email": "test-manager@neuralit.com", "phone": "9999999993"}
]

try:
    conn = pymysql.connect(host='10.10.0.89', user='test-hoshi', password='neural123', database='hoshi3')
    with conn.cursor() as cursor:
        for acc in accounts:
            cursor.execute('''
                UPDATE users 
                SET username=%s, email=%s, hashed_password=%s, status=1, failed_login_attempts=0, login_blocked_until=NULL
                WHERE user_id=%s
            ''', (acc["username"], acc["email"], PASSWORD_HASH, acc["user_id"]))
            
            cursor.execute('''
                UPDATE user_details
                SET ud_phone_number=%s
                WHERE ud_user_id=%s
            ''', (acc["phone"], acc["user_id"]))
        conn.commit()
    print("Database updated successfully.")
except Exception as e:
    print("Failed DB setup:", e)
