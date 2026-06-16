import pymysql

PASSWORD_HASH = '$2b$12$sPIhd/yeWInmU19dkmzpSe7zMf1J8CODu6LE1L8BNNnSeENpdE8xK'

try:
    conn = pymysql.connect(host='10.10.0.89', user='test-hoshi', password='neural123', database='hoshi3')
    with conn.cursor() as cursor:
        cursor.execute('''
            UPDATE users SET hashed_password=%s WHERE username IN ('test-admin', 'test-general', 'test-manager')
        ''', (PASSWORD_HASH,))
        conn.commit()
    print("Database hash updated to original.")
except Exception as e:
    print("Failed DB setup:", e)
