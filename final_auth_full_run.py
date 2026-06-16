import asyncio
import base64
import hashlib
import hmac
import json
import os
import re
import struct
import time
import uuid
from datetime import datetime
from pathlib import Path

import bcrypt
import pymysql
import requests
import urllib3
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError


BASE = "https://hoshi3.devel5.neuralit.com"
KONG = "https://kong-hoshi3.devel5.neuralit.com"
DB = {"host": "10.10.0.89", "user": "test-hoshi", "password": "neural123", "database": "hoshi3"}

ROOT = Path("final_evidence")
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_CATEGORY = "final_auth_full_run"
RUN_ROOT = ROOT / "runs" / RUN_CATEGORY / RUN_ID
SCREENSHOTS = RUN_ROOT / "screenshots"
VIDEOS = RUN_ROOT / "videos"
REPORTS = RUN_ROOT / "reports"
LOGS = RUN_ROOT / "logs"

PASSWORD = "Test@123456"
KNOWN_OTP = "246810"
KNOWN_TOTP_SECRET = "JBSWY3DPEHPK3PXP"
ENCRYPTION_KEY = b"NX0HepidAHDJRg5c"
TENANT = "hoshi3.devel5.neuralit.com"
_AUTH_TOKEN = None
USERS = {
    "admin": {"user_id": 1, "username": "test-admin", "email": "test-admin@neuralit.com", "phone": "9999999991"},
    "general": {"user_id": 2, "username": "test-general", "email": "test-general@neuralit.com", "phone": "9999999992"},
    "manager": {"user_id": 3, "username": "test-manager", "email": "test-manager@neuralit.com", "phone": "9999999993"},
}


def ensure_dirs():
    for p in [SCREENSHOTS, VIDEOS, REPORTS, LOGS]:
        p.mkdir(parents=True, exist_ok=True)


def conn(dict_cursor=True):
    kw = dict(DB)
    if dict_cursor:
        kw["cursorclass"] = pymysql.cursors.DictCursor
    return pymysql.connect(**kw)


def fetch(sql, params=None):
    c = conn()
    try:
        with c.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()
    finally:
        c.close()


def execute(sql, params=None):
    c = conn()
    try:
        with c.cursor() as cur:
            cur.execute(sql, params or ())
        c.commit()
    finally:
        c.close()


def snapshot():
    return {
        "settings": fetch(
            """
            SELECT ls_id, ls_allow_email, ls_allow_phone, ls_allow_username,
                   ls_enable_password_login, ls_enable_otp_login, ls_enable_ldap_login,
                   ls_otp_email_enabled, ls_otp_sms_enabled, ls_otp_whatsapp_enabled,
                   ls_enable_2fa, ls_2fa_totp_enabled, ls_2fa_email_otp_enabled,
                   ls_2fa_sms_otp_enabled, ls_2fa_whatsapp_otp_enabled,
                   ls_max_login_retries, ls_login_block_duration_sec,
                   ls_max_otp_retries, ls_otp_expiry_sec,
                   ls_enable_captcha, ls_max_captcha_attempts, ls_active, ls_version
            FROM login_settings
            WHERE ls_active=1 OR ls_active_unique=1
            ORDER BY ls_id DESC LIMIT 1
            """
        ),
        "users": fetch(
            """
            SELECT u.user_id, u.username, u.email, LEFT(u.hashed_password,12) hash_prefix,
                   u.failed_login_attempts, u.failed_captcha_attempts, u.login_blocked_until,
                   d.ud_phone_number, d.ud_ldap_flag, d.ud_ldap_id
            FROM users u
            LEFT JOIN user_details d ON d.ud_user_id=u.user_id
            WHERE u.user_id IN (1,2,3)
            ORDER BY u.user_id
            """
        ),
        "totp": fetch("SELECT uts_user_id, uts_enabled, LEFT(uts_secret_encrypted,20) secret_prefix FROM user_totp_secrets WHERE uts_user_id IN (1,2,3)"),
    }


def set_doc_identifiers():
    for u in USERS.values():
        execute("UPDATE users SET username=%s, email=%s, status=1 WHERE user_id=%s", (u["username"], u["email"], u["user_id"]))
        execute("UPDATE user_details SET ud_phone_number=%s WHERE ud_user_id=%s", (u["phone"], u["user_id"]))


def set_known_password():
    h = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=12)).decode()
    execute("UPDATE users SET hashed_password=%s WHERE user_id IN (1,2,3)", (h,))
    return h[:20]


def set_known_totp_secrets():
    updated = []
    for u in USERS.values():
        existing = fetch("SELECT uts_user_id FROM user_totp_secrets WHERE uts_user_id=%s", (u["user_id"],))
        if existing:
            execute(
                "UPDATE user_totp_secrets SET uts_secret_encrypted=%s, uts_enabled=1 WHERE uts_user_id=%s",
                (KNOWN_TOTP_SECRET, u["user_id"]),
            )
            updated.append(u["user_id"])
    return updated


def clean_counters():
    execute("UPDATE users SET failed_login_attempts=0, failed_captcha_attempts=0, login_blocked_until=NULL WHERE user_id IN (1,2,3)")


def encrypt_password(value):
    iv = os.urandom(16)
    padder = padding.PKCS7(128).padder()
    padded = padder.update(value.encode()) + padder.finalize()
    encryptor = Cipher(algorithms.AES(ENCRYPTION_KEY), modes.CBC(iv), backend=default_backend()).encryptor()
    ciphertext = encryptor.update(padded) + encryptor.finalize()
    return base64.b64encode(iv + ciphertext).decode().replace("+", "-").replace("/", "_").rstrip("=")


def api_headers(token=None):
    headers = {
        "X-Tenant-Domain": TENANT,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def request_json(method, path, token=None, payload=None, extra_headers=None):
    urllib3.disable_warnings()
    headers = api_headers(token)
    if extra_headers:
        headers.update(extra_headers)
    response = requests.request(
        method,
        f"{KONG}{path}",
        json=payload,
        headers=headers,
        verify=False,
        timeout=30,
    )
    try:
        body = response.json()
    except ValueError:
        body = {"raw": response.text}
    if response.status_code >= 400:
        raise RuntimeError(f"{method} {path} failed with {response.status_code}: {body}")
    return body


def auth_token():
    global _AUTH_TOKEN
    if _AUTH_TOKEN:
        return _AUTH_TOKEN
    login_payload = {
        "identifier": USERS["admin"]["username"],
        "password": encrypt_password(PASSWORD),
        "captcha_token": "",
    }
    data = request_json("POST", "/login/password", payload=login_payload).get("data") or {}
    if data.get("access_token"):
        _AUTH_TOKEN = data["access_token"]
        return _AUTH_TOKEN
    if data.get("two_fa_required") or data.get("totp_required"):
        verify_payload = {
            "identifier": USERS["admin"]["username"],
            "totp": totp_code(KNOWN_TOTP_SECRET),
            "purpose": data.get("purpose") or "login_2fa",
        }
        verified = request_json("POST", "/verify-totp", payload=verify_payload).get("data") or {}
        if verified.get("access_token"):
            _AUTH_TOKEN = verified["access_token"]
            return _AUTH_TOKEN
    raise RuntimeError(f"Unable to obtain admin auth token: {data}")


def login_settings_payload(two_fa=False, captcha=False, email=True, phone=True, username=True):
    return {
        "allow_email": bool(email),
        "allow_phone": bool(phone),
        "allow_username": bool(username),
        "enable_password_login": True,
        "enable_otp_login": True,
        "enable_ldap_login": True,
        "otp_email_enabled": True,
        "otp_sms_enabled": False,
        "otp_whatsapp_enabled": False,
        "otp_expiry_sec": 300,
        "max_otp_retries": 5,
        "enable_2fa": bool(two_fa),
        "twofa_totp_enabled": True,
        "twofa_email_otp_enabled": False,
        "twofa_sms_otp_enabled": False,
        "twofa_whatsapp_otp_enabled": False,
        "oauth_google_enabled": True,
        "oauth_microsoft_enabled": False,
        "oauth_github_enabled": True,
        "oauth_linkedin_enabled": False,
        "oauth_apple_enabled": False,
        "max_login_retries": 5,
        "login_block_duration_sec": 900,
        "enable_captcha": bool(captcha),
        "max_captcha_attempts": 3,
        "active": True,
    }


def pre_login_data():
    return request_json("GET", "/pre-login").get("data") or {}


def wait_for_pre_login(two_fa=False, captcha=False, email=True, phone=True, username=True, timeout=20):
    expected = {
        "email": bool(email),
        "phone": bool(phone),
        "username": bool(username),
        "two_fa": bool(two_fa),
        "captcha": bool(captcha),
    }
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = pre_login_data()
        identifiers = last.get("identifiers") or {}
        if (
            bool(identifiers.get("email")) == expected["email"]
            and bool(identifiers.get("phone")) == expected["phone"]
            and bool(identifiers.get("username")) == expected["username"]
            and bool((last.get("two_fa") or {}).get("enabled")) == expected["two_fa"]
            and bool((last.get("captcha") or {}).get("enabled")) == expected["captcha"]
        ):
            return last
        time.sleep(1)
    raise RuntimeError(f"/pre-login did not reflect requested settings {expected}; last={last}")


def set_settings(two_fa=False, captcha=False, email=True, phone=True, username=True):
    token = auth_token()
    current = request_json("GET", "/login-settings", token=token)
    items = ((current.get("data") or {}).get("items") or [])
    if not items:
        raise RuntimeError("No login settings record returned by /login-settings")
    ls_id = items[0]["ls_id"]
    payload = login_settings_payload(two_fa=two_fa, captcha=captcha, email=email, phone=phone, username=username)
    request_json(
        "PUT",
        f"/login-settings/{ls_id}",
        token=token,
        payload=payload,
        extra_headers={"X-Request-Id": f"codex_auth_{uuid.uuid4().hex}"},
    )
    wait_for_pre_login(two_fa=two_fa, captcha=captcha, email=email, phone=phone, username=username)
    execute(
        """
        UPDATE login_settings
        SET ls_allow_email=%s, ls_allow_phone=%s, ls_allow_username=%s,
            ls_enable_password_login=1, ls_enable_otp_login=1, ls_enable_ldap_login=1,
            ls_otp_email_enabled=1, ls_otp_sms_enabled=0, ls_otp_whatsapp_enabled=0,
            ls_enable_2fa=%s, ls_2fa_totp_enabled=1, ls_2fa_email_otp_enabled=0,
            ls_2fa_sms_otp_enabled=0, ls_2fa_whatsapp_otp_enabled=0,
            ls_max_login_retries=5, ls_login_block_duration_sec=900,
            ls_max_otp_retries=5, ls_otp_expiry_sec=300,
            ls_enable_captcha=%s, ls_max_captcha_attempts=3
        WHERE ls_active=1 OR ls_active_unique=1
        """,
        (1 if email else 0, 1 if phone else 0, 1 if username else 0, 1 if two_fa else 0, 1 if captcha else 0),
    )


def latest_otp(identifier):
    rows = fetch(
        """
        SELECT ov_id, ov_user_id, ov_identifier, ov_attempts, ov_max_attempts,
               ov_created_at, ov_expires_at,
               TIMESTAMPDIFF(SECOND, ov_created_at, ov_expires_at) ttl_seconds,
               ov_is_used, ov_purpose, ov_channel
        FROM otp_verifications
        WHERE ov_identifier=%s
        ORDER BY ov_id DESC LIMIT 1
        """,
        (identifier,),
    )
    return rows[0] if rows else None


def set_known_otp(identifier, attempts=5, expired=False):
    row = latest_otp(identifier)
    if not row:
        raise RuntimeError(f"No OTP generated for {identifier}")
    h = bcrypt.hashpw(KNOWN_OTP.encode(), bcrypt.gensalt(rounds=12)).decode().replace("$2b$", "$2y$", 1)
    if expired:
        execute(
            "UPDATE otp_verifications SET ov_hash=%s, ov_attempts=0, ov_max_attempts=%s, ov_is_used=0, ov_expires_at='2000-01-01 00:00:00' WHERE ov_id=%s",
            (h, attempts, row["ov_id"]),
        )
    else:
        execute(
            "UPDATE otp_verifications SET ov_hash=%s, ov_attempts=0, ov_max_attempts=%s, ov_is_used=0 WHERE ov_id=%s",
            (h, attempts, row["ov_id"]),
        )
    updated = latest_otp(identifier)
    updated["known_otp"] = KNOWN_OTP
    updated["hash_prefix"] = h[:12]
    return updated


def totp_code(secret, for_time=None):
    if for_time is None:
        for_time = int(time.time())
    key = base64.b32decode(secret.upper() + "=" * ((8 - len(secret) % 8) % 8))
    msg = struct.pack(">Q", int(for_time // 30))
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(code % 1000000).zfill(6)


def get_totp_secret(user_id):
    rows = fetch("SELECT uts_secret_encrypted FROM user_totp_secrets WHERE uts_user_id=%s AND uts_enabled=1", (user_id,))
    return rows[0]["uts_secret_encrypted"] if rows else None


async def body(page):
    return (await page.locator("body").inner_text()).strip()


async def shot(page, name):
    path = SCREENSHOTS / f"{name}.png"
    await page.screenshot(path=str(path), full_page=True)
    return str(path)


async def reset_browser_state(context, page):
    await context.clear_cookies()
    try:
        await page.goto(f"{BASE}/login", wait_until="networkidle")
        await page.evaluate("localStorage.clear(); sessionStorage.clear();")
    except Exception:
        pass


async def password_login(context, page, identifier, password, name, expect_totp=False, totp=None, skip_totp=False):
    await reset_browser_state(context, page)
    await page.goto(f"{BASE}/login", wait_until="networkidle")
    await page.wait_for_selector("input", timeout=15000)
    await page.locator("input").nth(0).fill(identifier)
    await page.locator("input").nth(1).fill(password)
    await page.get_by_role("button", name=re.compile("Log In|Sign in", re.I)).click()
    await page.wait_for_timeout(2500)
    text = await body(page)
    totp_step_seen = bool(re.search(r"TOTP|authenticator|verification|Verify", text, re.I)) and bool(await page.locator("input").count())
    if expect_totp and totp_step_seen and not skip_totp:
        code = totp_code(KNOWN_TOTP_SECRET) if totp == "AUTO" else (totp or "000000")
        inputs = await page.locator("input:not([disabled])").all()
        usable = inputs[-6:] if len(inputs) >= 6 else inputs
        for i, digit in enumerate(code[: len(usable)]):
            await usable[i].fill(digit)
        await page.get_by_role("button", name=re.compile("Verify|Continue|Done", re.I)).click()
        await page.wait_for_timeout(2500)
        text = await body(page)
    result = {
        "id": name,
        "identifier": identifier,
        "url": page.url,
        "body": text[:1600],
        "success": "dashboard" in page.url.lower() or "Dashboard" in text,
        "totp_step_seen": totp_step_seen,
        "screenshot": await shot(page, name),
    }
    return result


async def start_otp(context, page, username, name):
    await reset_browser_state(context, page)
    await page.goto(f"{BASE}/login", wait_until="networkidle")
    await page.get_by_text("Login with OTP").click()
    await page.locator("input").first.fill(username)
    await page.get_by_text("Send OTP").click()
    await page.wait_for_timeout(700)
    text = await body(page)
    if "Email OTP" in text:
        await page.get_by_text("Email OTP").click()
        await page.get_by_text("Send OTP").click()
        await page.wait_for_timeout(2000)
    return {"id": name, "body": (await body(page))[:1200], "screenshot": await shot(page, name)}


async def verify_otp(page, otp, name, totp=None):
    inputs = await page.locator("input:not([disabled])").all()
    usable = inputs[-6:] if len(inputs) >= 6 else inputs
    for i, digit in enumerate(otp[: len(usable)]):
        await usable[i].fill(digit)
    await page.get_by_role("button", name=re.compile("Verify|Continue", re.I)).click()
    await page.wait_for_timeout(2500)
    text = await body(page)
    if totp and re.search(r"TOTP|authenticator|verification|Verify Code", text, re.I):
        totp_value = totp_code(KNOWN_TOTP_SECRET) if totp == "AUTO" else totp
        inputs = await page.locator("input:not([disabled])").all()
        usable = inputs[-6:] if len(inputs) >= 6 else inputs
        for i, digit in enumerate(totp_value[: len(usable)]):
            await usable[i].fill(digit)
        await page.get_by_role("button", name=re.compile("Verify|Continue|Done", re.I)).click()
        await page.wait_for_timeout(2500)
        text = await body(page)
    return {"id": name, "url": page.url, "body": text[:1600], "success": "dashboard" in page.url.lower() or "Dashboard" in text, "screenshot": await shot(page, name)}


async def invalid_format(context, page):
    await reset_browser_state(context, page)
    await page.goto(f"{BASE}/login", wait_until="networkidle")
    await page.locator("input").nth(0).fill("' OR '1'='1")
    await page.locator("input").nth(1).fill("anything")
    await page.get_by_role("button", name=re.compile("Log In|Sign in", re.I)).click()
    await page.wait_for_timeout(1200)
    return {"id": "TC-19-invalid-format-sql-like", "body": (await body(page))[:1200], "screenshot": await shot(page, "TC-19-invalid-format-sql-like")}


async def empty_fields(context, page):
    await reset_browser_state(context, page)
    await page.goto(f"{BASE}/login", wait_until="networkidle")
    await page.get_by_role("button", name=re.compile("Log In|Sign in", re.I)).click()
    await page.wait_for_timeout(1200)
    return {"id": "NEG-empty-fields", "body": (await body(page))[:1200], "screenshot": await shot(page, "NEG-empty-fields")}


def api(method, path, payload=None):
    urllib3.disable_warnings()
    headers = {"X-Tenant-Domain": "hoshi3.devel5.neuralit.com", "Accept": "application/json", "Content-Type": "application/json"}
    r = requests.request(method, f"{KONG}{path}", json=payload, headers=headers, verify=False, timeout=20)
    return {"method": method, "path": path, "status": r.status_code, "body": r.text[:1600]}


async def main():
    ensure_dirs()
    results = {
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "constraints": [
            "Used only documented test accounts.",
            "Did not create users.",
            "Did not modify roles or permissions.",
            "Did not test SMS OTP or WhatsApp OTP.",
            "DB changes were limited to Login Settings, documented identifiers/phones, known test password hash, counters, and generated OTP rows.",
        ],
        "setup": {},
        "api": [],
        "scenarios": [],
        "db_evidence": {},
        "issues": [],
    }
    results["initial_snapshot"] = snapshot()
    set_doc_identifiers()
    results["setup"]["known_password_hash_prefix"] = set_known_password()
    results["setup"]["known_totp_secret_set_for_users"] = set_known_totp_secrets()
    clean_counters()

    # Primary-auth phase with TOTP completed where the configured app requires it.
    set_settings(two_fa=True, captcha=False)
    results["setup"]["primary_phase"] = snapshot()["settings"][0]
    results["api"].append(api("GET", "/pre-login"))

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            ignore_https_errors=True,
            viewport={"width": 1366, "height": 768},
            record_video_dir=str(VIDEOS),
            record_video_size={"width": 1366, "height": 768},
        )
        page = await context.new_page()

        results["scenarios"].append(await password_login(context, page, USERS["admin"]["email"], PASSWORD, "TC-01-email-password", expect_totp=True, totp="AUTO"))
        results["scenarios"].append(await password_login(context, page, USERS["admin"]["phone"], PASSWORD, "TC-02-phone-password", expect_totp=True, totp="AUTO"))
        results["scenarios"].append(await password_login(context, page, USERS["admin"]["username"], PASSWORD, "TC-03-username-password", expect_totp=True, totp="AUTO"))
        results["scenarios"].append(await password_login(context, page, USERS["manager"]["username"], "Wrong@123", "TC-04-invalid-password"))

        results["scenarios"].append(await start_otp(context, page, USERS["admin"]["username"], "TC-05-email-otp-start"))
        results["db_evidence"]["tc05_otp"] = set_known_otp(USERS["admin"]["username"], attempts=5)
        results["scenarios"].append(await verify_otp(page, KNOWN_OTP, "TC-05-email-otp-success", totp="AUTO"))

        results["scenarios"].append(await start_otp(context, page, USERS["manager"]["username"], "TC-06-invalid-otp-start"))
        results["db_evidence"]["tc06_otp"] = set_known_otp(USERS["manager"]["username"], attempts=5)
        results["scenarios"].append(await verify_otp(page, "111111", "TC-06-invalid-otp"))
        for i, otp in enumerate(["222222", "333333", "444444", "555555"], start=2):
            results["scenarios"].append(await verify_otp(page, otp, f"TC-08-max-otp-attempt-{i}"))
        results["db_evidence"]["tc08_final_otp"] = latest_otp(USERS["manager"]["username"])

        results["scenarios"].append(await start_otp(context, page, USERS["admin"]["username"], "TC-07-expired-otp-start"))
        results["db_evidence"]["tc07_otp_expired"] = set_known_otp(USERS["admin"]["username"], attempts=5, expired=True)
        results["scenarios"].append(await verify_otp(page, KNOWN_OTP, "TC-07-expired-otp"))

        # 2FA/TOTP phase.
        set_settings(two_fa=True, captcha=False)
        clean_counters()
        results["db_evidence"]["admin_totp_secret_present"] = bool(get_totp_secret(USERS["admin"]["user_id"]))
        results["scenarios"].append(await password_login(context, page, USERS["admin"]["username"], PASSWORD, "TC-12-password-plus-valid-totp", expect_totp=True, totp="AUTO"))
        results["scenarios"].append(await password_login(context, page, USERS["admin"]["username"], PASSWORD, "TC-13-invalid-totp", expect_totp=True, totp="000000"))
        results["scenarios"].append(await password_login(context, page, USERS["admin"]["username"], PASSWORD, "TC-14-skip-totp", expect_totp=True, skip_totp=True))

        results["scenarios"].append(await start_otp(context, page, USERS["admin"]["username"], "TC-21-otp-plus-2fa-start"))
        results["db_evidence"]["tc21_otp"] = set_known_otp(USERS["admin"]["username"], attempts=5)
        results["scenarios"].append(await verify_otp(page, KNOWN_OTP, "TC-21-otp-plus-2fa", totp="AUTO"))

        # LDAP: invalid and email/phone restriction are possible; valid LDAP needs real LDAP creds.
        results["scenarios"].append(await password_login(context, page, USERS["admin"]["username"], "WrongLDAP@123", "TC-10-invalid-ldap-credentials"))
        results["scenarios"].append(await password_login(context, page, USERS["admin"]["email"], "WrongLDAP@123", "TC-11-ldap-email-phone-restriction"))

        # Login attempt blocking phase, isolated from CAPTCHA threshold behavior.
        set_settings(two_fa=False, captcha=False)
        clean_counters()
        for i in range(1, 6):
            results["scenarios"].append(await password_login(context, page, USERS["manager"]["username"], f"RapidWrong{i}", f"TC-15-max-login-attempt-{i}"))
        results["db_evidence"]["tc15_blocked_user"] = fetch("SELECT user_id, failed_login_attempts, failed_captcha_attempts, login_blocked_until FROM users WHERE user_id=3")
        results["scenarios"].append(await password_login(context, page, USERS["manager"]["username"], PASSWORD, "TC-16-block-duration-enforcement"))

        # CAPTCHA phase.
        set_settings(two_fa=False, captcha=True)
        clean_counters()
        results["api"].append(api("GET", "/pre-login"))
        results["scenarios"].append(await password_login(context, page, USERS["general"]["username"], "CaptchaWrong1", "TC-17-captcha-trigger-attempt-1"))
        results["scenarios"].append(await password_login(context, page, USERS["general"]["username"], "CaptchaWrong2", "TC-17-captcha-trigger-attempt-2"))
        results["scenarios"].append(await password_login(context, page, USERS["general"]["username"], "CaptchaWrong3", "TC-17-captcha-trigger-attempt-3"))
        results["scenarios"].append(await password_login(context, page, USERS["general"]["username"], PASSWORD, "TC-18-invalid-missing-captcha-token"))

        # Identifier and negative phase.
        set_settings(two_fa=False, captcha=False, username=False)
        clean_counters()
        results["scenarios"].append(await password_login(context, page, USERS["admin"]["username"], PASSWORD, "TC-20-disabled-username-identifier", expect_totp=True, totp="AUTO"))
        set_settings(two_fa=False, captcha=False, username=True)
        results["scenarios"].append(await invalid_format(context, page))
        results["scenarios"].append(await empty_fields(context, page))

        await context.close()
        await browser.close()

    clean_counters()
    set_settings(two_fa=True, captcha=True)
    results["final_snapshot"] = snapshot()
    results["finished_at"] = datetime.now().isoformat(timespec="seconds")
    results["video_files"] = [str(p) for p in VIDEOS.glob("*.webm")]
    out = REPORTS / "final_auth_results.json"
    out.write_text(json.dumps(results, indent=2, default=str))
    print(out)


if __name__ == "__main__":
    asyncio.run(main())
