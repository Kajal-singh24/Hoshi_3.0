import pymysql

PASSWORD_HASH = '$2y$10$8K1p/a0daMkiuLp.248pTeSstGInZJ.Vn7A2.Wz.Nf5ySbWn.3PPe' # 123456

try:
    conn = pymysql.connect(host='10.10.0.89', user='test-hoshi', password='neural123', database='hoshi3')
    with conn.cursor() as cursor:
        cursor.execute('''
            UPDATE users SET hashed_password=%s WHERE username IN ('test-admin', 'test-general', 'test-manager')
        ''', (PASSWORD_HASH,))
        conn.commit()
    print("Database hash updated to 2y scheme.")
except Exception as e:
    print("Failed DB setup:", e)
