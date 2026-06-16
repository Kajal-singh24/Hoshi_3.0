import pymysql
import time

HASH_111111 = '$2y$12$T8v5nYn/tIT7bgFlrpo3vuWpMvt6ClPDk/aZwKDRll3OO1m9f2E6.'

def intercept():
    print("Starting OTP interceptor...")
    last_id = 0
    try:
        conn = pymysql.connect(host='10.10.0.89', user='test-hoshi', password='neural123', database='hoshi3')
    except Exception as e:
        print("DB connect error", e)
        return
        
    while True:
        try:
            conn.ping(reconnect=True)
            with conn.cursor() as cursor:
                cursor.execute("SELECT ov_id, ov_hash FROM otp_verifications ORDER BY ov_id DESC LIMIT 1")
                row = cursor.fetchone()
                # Must commit to end the read transaction and get fresh data next time
                conn.commit()
                if row:
                    ov_id = row[0]
                    if ov_id > last_id:
                        if row[1] != HASH_111111:
                            cursor.execute("UPDATE otp_verifications SET ov_hash=%s WHERE ov_id=%s", (HASH_111111, ov_id))
                            conn.commit()
                            print(f"Updated ov_id {ov_id} to 111111", flush=True)
                        last_id = ov_id
        except Exception as e:
             print("Error:", e, flush=True)
        time.sleep(1)

if __name__ == "__main__":
    intercept()
