import requests

url = "https://hoshi3.devel5.neuralit.com/api/v1/auth/login"
payload = {"identifier": "test-admin@neuralit.com", "password": "password"}
headers = {"Content-Type": "application/json", "Accept": "application/json"}
try:
    res = requests.post(url, json=payload, headers=headers, verify=False)
    print("Status:", res.status_code)
    print("Response:", res.text)
except Exception as e:
    print("Error:", e)
