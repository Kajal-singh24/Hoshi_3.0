import pymysql

try:
    conn = pymysql.connect(host='10.10.0.89', user='test-hoshi', password='neural123', database='hoshi3')
    with conn.cursor(pymysql.cursors.DictCursor) as cursor:
        cursor.execute("SELECT * FROM otp_verifications ORDER BY created_at DESC LIMIT 5;")
        for row in cursor.fetchall():
            print(row)
except Exception as e:
    print(e)
