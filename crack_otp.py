import bcrypt
import multiprocessing

hash_val = b'$2b$12$nu.73xPBNShtyXZ11Q4RZez.MVq4Qh2WJ/3sIKEoRIcUN0oBpvDF2'

def check_range(start, end):
    for i in range(start, end):
        otp = f"{i:06d}"
        if bcrypt.checkpw(otp.encode(), hash_val):
            print("FOUND OTP:", otp)
            return otp
    return None

def main():
    pool_size = multiprocessing.cpu_count()
    chunk_size = 1000000 // pool_size
    ranges = [(i*chunk_size, (i+1)*chunk_size) for i in range(pool_size)]
    ranges[-1] = (ranges[-1][0], 1000000)
    
    with multiprocessing.Pool(pool_size) as p:
        results = p.starmap(check_range, ranges)
        
    for r in results:
        if r:
            with open("otp_found.txt", "w") as f:
                f.write(r)

if __name__ == "__main__":
    main()
