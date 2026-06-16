import asyncio
import base64
import copy
import hashlib
import hmac
import json
import struct
import time
from datetime import datetime, timezone
from pathlib import Path

import bcrypt
import pymysql
import requests
import urllib3
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError


BASE_URL = "https://hoshi3.devel5.neuralit.com"
KONG_URL = "https://kong-hoshi3.devel5.neuralit.com"
DB = {
    "host": "10.10.0.89",
    "user": "test-hoshi",
    "password": "neural123",
    "database": "hoshi3",
}

RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
ARTIFACTS = Path("test_artifacts_full") / "comprehensive_auth_runner" / RUN_ID
SCREENSHOTS = ARTIFACTS / "screenshots"
VIDEOS = ARTIFACTS / "videos"
REPORTS = ARTIFACTS / "reports"

KNOWN_PASSWORD = "Test@123456"
KNOWN_OTP = "246810"
KNOWN_PASSWORD_HASH = "$2y$10$8K1p/a0daMkiuLp.248pTeSstGInZJ.Vn7A2.Wz.Nf5ySbWn.3PPe"  # 123456 fallback from prior test fixture

USERS = {
    "admin": {"user_id": 1, "username": "test-admin", "email": "test-admin@neuralit.com", "phone": "9999999991"},
    "general": {"user_id": 2, "username": "test-general", "email": "test-general@neuralit.com", "phone": "9999999992"},
    "manager": {"user_id": 3, "username": "test-manager", "email": "test-manager@neuralit.com", "phone": "9999999993"},
}


def ensure_dirs():
    for path in [SCREENSHOTS, VIDEOS, REPORTS]:
        path.mkdir(parents=True, exist_ok=True)


def now():
    return datetime.now().isoformat(timespec="seconds")


def db_conn(dict_cursor=True):
    cursorclass = pymysql.cursors.DictCursor if dict_cursor else None
    kwargs = dict(DB)
    if cursorclass:
        kwargs["cursorclass"] = cursorclass
    return pymysql.connect(**kwargs)


def fetch_all(sql, params=None):
    conn = db_conn()
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, params or ())
            return cursor.fetchall()
    finally:
        conn.close()


def execute(sql, params=None):
    conn = db_conn()
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, params or ())
        conn.commit()
    finally:
        conn.close()


def backup_state():
    return {
        "login_settings": fetch_all("SELECT * FROM login_settings WHERE ls_active=1 OR ls_active_unique=1 ORDER BY ls_id DESC LIMIT 1"),
        "users": fetch_all("SELECT user_id, username, email, hashed_password, status, failed_login_attempts, failed_captcha_attempts, login_blocked_until FROM users WHERE user_id IN (1,2,3) ORDER BY user_id"),
        "user_details": fetch_all("SELECT ud_user_id, ud_phone_number, ud_ldap_flag, ud_ldap_id FROM user_details WHERE ud_user_id IN (1,2,3) ORDER BY ud_user_id"),
        "totp": fetch_all("SELECT * FROM user_totp_secrets WHERE uts_user_id IN (1,2,3)"),
    }


def apply_login_settings(**overrides):
    row = fetch_all("SELECT ls_id FROM login_settings WHERE ls_active=1 OR ls_active_unique=1 ORDER BY ls_id DESC LIMIT 1")[0]
    assignments = ", ".join(f"{key}=%s" for key in overrides)
    execute(f"UPDATE login_settings SET {assignments} WHERE ls_id=%s", [*overrides.values(), row["ls_id"]])


def apply_document_precondition(two_fa=False, captcha=False, max_otp=5):
    apply_login_settings(
        ls_allow_email=1,
        ls_allow_phone=1,
        ls_allow_username=1,
        ls_enable_password_login=1,
        ls_enable_otp_login=1,
        ls_enable_ldap_login=1,
        ls_otp_email_enabled=1,
        ls_otp_sms_enabled=0,
        ls_otp_whatsapp_enabled=0,
        ls_enable_2fa=1 if two_fa else 0,
        ls_2fa_totp_enabled=1,
        ls_2fa_email_otp_enabled=0,
        ls_2fa_sms_otp_enabled=0,
        ls_2fa_whatsapp_otp_enabled=0,
        ls_max_login_retries=5,
        ls_login_block_duration_sec=900,
        ls_max_otp_retries=max_otp,
        ls_otp_expiry_sec=300,
        ls_enable_captcha=1 if captcha else 0,
        ls_max_captcha_attempts=3,
    )


def set_known_passwords(password=KNOWN_PASSWORD):
    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()
    execute("UPDATE users SET hashed_password=%s, status=1 WHERE user_id IN (1,2,3)", (hashed,))
    return hashed


def reset_test_account_counters():
    execute("UPDATE users SET failed_login_attempts=0, failed_captcha_attempts=0, login_blocked_until=NULL WHERE user_id IN (1,2,3)")


def set_document_identifiers():
    for user in USERS.values():
        execute("UPDATE users SET username=%s, email=%s WHERE user_id=%s", (user["username"], user["email"], user["user_id"]))
        execute("UPDATE user_details SET ud_phone_number=%s WHERE ud_user_id=%s", (user["phone"], user["user_id"]))


def set_latest_otp(identifier, otp=KNOWN_OTP, max_attempts=5):
    hashed = bcrypt.hashpw(otp.encode(), bcrypt.gensalt(rounds=12)).decode().replace("$2b$", "$2y$", 1)
    latest = fetch_all(
        "SELECT ov_id FROM otp_verifications WHERE ov_identifier=%s ORDER BY ov_id DESC LIMIT 1",
        (identifier,),
    )
    if not latest:
        raise RuntimeError(f"No OTP row found for {identifier}")
    execute("UPDATE otp_verifications SET ov_hash=%s, ov_attempts=0, ov_max_attempts=%s, ov_is_used=0 WHERE ov_id=%s", (hashed, max_attempts, latest[0]["ov_id"]))
    return {"ov_id": latest[0]["ov_id"], "known_otp": otp, "hash_prefix": hashed[:12]}


def get_latest_otp(identifier):
    rows = fetch_all(
        """
        SELECT ov_id, ov_identifier, ov_attempts, ov_max_attempts, ov_created_at, ov_expires_at,
               TIMESTAMPDIFF(SECOND, ov_created_at, ov_expires_at) AS ttl_seconds, ov_is_used,
               ov_purpose, ov_channel
        FROM otp_verifications
        WHERE ov_identifier=%s
        ORDER BY ov_id DESC
        LIMIT 1
        """,
        (identifier,),
    )
    return rows[0] if rows else None


def totp_code(secret, for_time=None, digits=6, interval=30):
    if for_time is None:
        for_time = int(time.time())
    key = base64.b32decode(secret.upper() + "=" * ((8 - len(secret) % 8) % 8))
    counter = int(for_time // interval)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(code % (10**digits)).zfill(digits)


def get_totp_secret(user_id=1):
    rows = fetch_all("SELECT uts_secret_encrypted FROM user_totp_secrets WHERE uts_user_id=%s AND uts_enabled=1", (user_id,))
    if not rows:
        raise RuntimeError(f"No enabled TOTP secret for user {user_id}")
    return rows[0]["uts_secret_encrypted"]


async def body_text(page):
    return (await page.locator("body").inner_text()).strip()


async def shot(page, name):
    path = SCREENSHOTS / f"{name}.png"
    await page.screenshot(path=str(path), full_page=True)
    return str(path)


async def login_page(page):
    await page.goto(f"{BASE_URL}/login", wait_until="networkidle")


async def password_login(page, identifier, password, name):
    await login_page(page)
    await page.locator("input").nth(0).fill(identifier)
    await page.locator("input").nth(1).fill(password)
    await page.get_by_role("button", name="Log In").click()
    await page.wait_for_timeout(2500)
    text = await body_text(page)
    return {"id": name, "body": text[:1200], "url": page.url, "success": "dashboard" in page.url.lower() or "Dashboard" in text, "screenshot": await shot(page, name)}


async def logout_best_effort(page):
    try:
        await page.goto(f"{BASE_URL}/login", wait_until="networkidle")
    except Exception:
        pass


async def otp_start(page, username, name):
    await login_page(page)
    await page.get_by_text("Login with OTP").click()
    await page.locator("input").first.fill(username)
    await page.get_by_text("Send OTP").click()
    await page.wait_for_timeout(700)
    await page.get_by_text("Email OTP").click()
    await page.get_by_text("Send OTP").click()
    await page.wait_for_timeout(1800)
    return {"id": name, "body": (await body_text(page))[:1200], "screenshot": await shot(page, name)}


async def otp_verify(page, otp, name):
    inputs = await page.locator("input").all()
    for i, digit in enumerate(otp):
        await inputs[i].fill(digit)
    await page.get_by_text("Verify").click()
    await page.wait_for_timeout(2500)
    text = await body_text(page)
    return {"id": name, "body": text[:1200], "url": page.url, "success": "dashboard" in page.url.lower() or "Dashboard" in text, "screenshot": await shot(page, name)}


async def totp_login(page, username, password, secret, name, skip=False, invalid=False):
    await login_page(page)
    await page.locator("input").nth(0).fill(username)
    await page.locator("input").nth(1).fill(password)
    await page.get_by_role("button", name="Log In").click()
    await page.wait_for_timeout(2500)
    if skip:
        return {"id": name, "body": (await body_text(page))[:1200], "url": page.url, "success": False, "screenshot": await shot(page, name)}
    code = "000000" if invalid else totp_code(secret)
    inputs = await page.locator("input").all()
    otp_inputs = inputs[-6:] if len(inputs) >= 6 else inputs
    for i, digit in enumerate(code):
        await otp_inputs[i].fill(digit)
    try:
        await page.get_by_text("Verify").click(timeout=3000)
    except PlaywrightTimeoutError:
        await page.locator("button[type='submit']").click()
    await page.wait_for_timeout(3000)
    text = await body_text(page)
    return {"id": name, "body": text[:1200], "url": page.url, "totp_used": code, "success": "dashboard" in page.url.lower() or "Dashboard" in text, "screenshot": await shot(page, name)}


async def disabled_identifier_check(page, field, value, name):
    if field == "username":
        apply_login_settings(ls_allow_username=0)
    elif field == "phone":
        apply_login_settings(ls_allow_phone=0)
    elif field == "email":
        apply_login_settings(ls_allow_email=0)
    await page.wait_for_timeout(1000)
    result = await password_login(page, value, KNOWN_PASSWORD, name)
    apply_login_settings(ls_allow_email=1, ls_allow_phone=1, ls_allow_username=1)
    return result


async def main():
    ensure_dirs()
    results = {
        "started_at": now(),
        "known_password": KNOWN_PASSWORD,
        "known_otp": KNOWN_OTP,
        "notes": [],
        "backup": backup_state(),
        "setup_changes": [],
        "scenarios": [],
        "api": [],
        "video_files": [],
    }

    try:
        reset_test_account_counters()
        set_document_identifiers()
        password_hash = set_known_passwords()
        results["setup_changes"].append({"change": "Set known bcrypt password for user_id 1,2,3", "hash_prefix": password_hash[:12]})
        apply_document_precondition(two_fa=False, captcha=False, max_otp=5)
        results["setup_changes"].append({"change": "Applied Login Settings precondition for password/OTP phase with 2FA off and CAPTCHA off"})

        urllib3.disable_warnings()
        api_headers = {"X-Tenant-Domain": "hoshi3.devel5.neuralit.com", "Accept": "application/json"}
        for method, path, payload in [
            ("GET", "/pre-login", None),
            ("POST", "/send-otp", {"identifier": "not-a-valid-user", "otp_channel": "email", "purpose": "login_primary"}),
        ]:
            resp = requests.request(method, f"{KONG_URL}{path}", headers=api_headers, json=payload, verify=False, timeout=20)
            results["api"].append({"method": method, "path": path, "status": resp.status_code, "body": resp.text[:1200]})

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                ignore_https_errors=True,
                viewport={"width": 1366, "height": 768},
                record_video_dir=str(VIDEOS),
                record_video_size={"width": 1366, "height": 768},
            )
            page = await context.new_page()

            results["scenarios"].append(await password_login(page, USERS["general"]["email"], KNOWN_PASSWORD, "TC-01-email-password-success"))
            results["scenarios"].append(await password_login(page, USERS["general"]["phone"], KNOWN_PASSWORD, "TC-02-phone-password-success"))
            results["scenarios"].append(await password_login(page, USERS["manager"]["username"], KNOWN_PASSWORD, "TC-03-username-password-success"))
            results["scenarios"].append(await password_login(page, USERS["manager"]["username"], "wrong-password", "TC-04-invalid-password"))

            results["scenarios"].append(await otp_start(page, USERS["general"]["username"], "TC-05-email-otp-start"))
            results["setup_changes"].append({"change": "Updated latest OTP hash for TC-05", **set_latest_otp(USERS["general"]["username"], KNOWN_OTP, max_attempts=5)})
            results["scenarios"].append(await otp_verify(page, KNOWN_OTP, "TC-05-email-otp-success"))
            results["scenarios"][-1]["otp_db"] = copy.deepcopy(get_latest_otp(USERS["general"]["username"]))

            results["scenarios"].append(await otp_start(page, USERS["manager"]["username"], "TC-06-invalid-otp-start"))
            results["setup_changes"].append({"change": "Updated latest OTP hash for TC-06/TC-08", **set_latest_otp(USERS["manager"]["username"], KNOWN_OTP, max_attempts=5)})
            results["scenarios"].append(await otp_verify(page, "111111", "TC-06-invalid-otp"))
            for idx, otp in enumerate(["222222", "333333", "444444", "555555"], start=2):
                results["scenarios"].append(await otp_verify(page, otp, f"TC-08-max-otp-attempt-{idx}"))
            results["scenarios"][-1]["otp_db"] = copy.deepcopy(get_latest_otp(USERS["manager"]["username"]))

            results["scenarios"].append(await otp_start(page, USERS["general"]["username"], "TC-07-expired-otp-start"))
            results["setup_changes"].append({"change": "Updated latest OTP hash for TC-07, then waited 306 seconds", **set_latest_otp(USERS["general"]["username"], KNOWN_OTP, max_attempts=5)})
            await page.wait_for_timeout(306000)
            results["scenarios"].append(await otp_verify(page, KNOWN_OTP, "TC-07-expired-otp"))

            apply_document_precondition(two_fa=True, captcha=False, max_otp=5)
            results["setup_changes"].append({"change": "Enabled 2FA/TOTP for TOTP phase"})
            secret = get_totp_secret(USERS["admin"]["user_id"])
            results["scenarios"].append(await totp_login(page, USERS["admin"]["username"], KNOWN_PASSWORD, secret, "TC-12-password-totp-success"))
            results["scenarios"].append(await totp_login(page, USERS["admin"]["username"], KNOWN_PASSWORD, secret, "TC-13-invalid-totp", invalid=True))
            results["scenarios"].append(await totp_login(page, USERS["admin"]["username"], KNOWN_PASSWORD, secret, "TC-14-skip-totp", skip=True))

            apply_document_precondition(two_fa=False, captcha=False, max_otp=5)
            reset_test_account_counters()
            for i in range(1, 6):
                results["scenarios"].append(await password_login(page, USERS["manager"]["username"], f"wrong-{i}", f"TC-15-max-login-attempt-{i}"))
            results["scenarios"].append(await password_login(page, USERS["manager"]["username"], KNOWN_PASSWORD, "TC-16-block-duration-immediate"))

            results["scenarios"].append(await disabled_identifier_check(page, "username", USERS["manager"]["username"], "TC-20-disabled-username"))

            await login_page(page)
            await page.get_by_role("button", name="Log In").click()
            await page.wait_for_timeout(1000)
            results["scenarios"].append({"id": "NEG-empty-fields", "body": (await body_text(page))[:1200], "screenshot": await shot(page, "NEG-empty-fields")})

            await login_page(page)
            await page.locator("input").nth(0).fill("' OR '1'='1")
            await page.locator("input").nth(1).fill(KNOWN_PASSWORD)
            await page.get_by_role("button", name="Log In").click()
            await page.wait_for_timeout(1500)
            results["scenarios"].append({"id": "NEG-sql-like-input", "body": (await body_text(page))[:1200], "screenshot": await shot(page, "NEG-sql-like-input")})

            await context.close()
            await browser.close()

        apply_document_precondition(two_fa=True, captcha=True, max_otp=5)
        results["setup_changes"].append({"change": "Left Login Settings in mandatory document precondition for human LDAP/CAPTCHA pass"})
        reset_test_account_counters()

    finally:
        results["final_db_snapshot"] = backup_state()
        results["finished_at"] = now()
        for video in VIDEOS.glob("*.webm"):
            results["video_files"].append(str(video))
        out = REPORTS / "comprehensive_auth_results.json"
        out.write_text(json.dumps(results, indent=2, default=str))
        print(out)


if __name__ == "__main__":
    asyncio.run(main())
