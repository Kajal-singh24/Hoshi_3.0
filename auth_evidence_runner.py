import asyncio
import json
import re
from datetime import datetime
from pathlib import Path

import pymysql
import requests
import urllib3
from playwright.async_api import async_playwright


BASE_URL = "https://hoshi3.devel5.neuralit.com"
KONG_URL = "https://kong-hoshi3.devel5.neuralit.com"
DB = {
    "host": "10.10.0.89",
    "user": "test-hoshi",
    "password": "neural123",
    "database": "hoshi3",
}

RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
ARTIFACTS = Path("test_artifacts") / "auth_evidence_runner" / RUN_ID
SCREENSHOTS = ARTIFACTS / "screenshots"
VIDEOS = ARTIFACTS / "videos"
NETWORK = ARTIFACTS / "network"
REPORTS = ARTIFACTS / "reports"

ACCOUNTS = {
    "admin": {"user_id": 1, "username": "test-admin", "email": "test-admin@neuralit.com", "phone": "9999999991"},
    "general": {"user_id": 2, "username": "test-general", "email": "test-general@neuralit.com", "phone": "9999999992"},
    "manager": {"user_id": 3, "username": "test-manager", "email": "test-manager@neuralit.com", "phone": "9999999993"},
}


def now():
    return datetime.now().isoformat(timespec="seconds")


def ensure_dirs():
    for path in [SCREENSHOTS, VIDEOS, NETWORK, REPORTS]:
        path.mkdir(parents=True, exist_ok=True)


def db_fetch(sql, params=None):
    conn = pymysql.connect(**DB, cursorclass=pymysql.cursors.DictCursor)
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, params or ())
            return cursor.fetchall()
    finally:
        conn.close()


def sanitize_response_text(text):
    if not text:
        return ""
    text = re.sub(r'("access_token"\\s*:\\s*")[^"]+', r"\1<redacted>", text)
    text = re.sub(r'("refresh_token"\\s*:\\s*")[^"]+', r"\1<redacted>", text)
    return text[:1500]


def call_api(method, path, payload=None):
    urllib3.disable_warnings()
    headers = {
        "X-Tenant-Domain": "hoshi3.devel5.neuralit.com",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    response = requests.request(
        method,
        f"{KONG_URL}{path}",
        headers=headers,
        json=payload,
        timeout=20,
        verify=False,
    )
    return {
        "method": method,
        "path": path,
        "status": response.status_code,
        "response": sanitize_response_text(response.text),
    }


async def screenshot(page, name):
    path = SCREENSHOTS / f"{name}.png"
    await page.screenshot(path=str(path), full_page=True)
    return str(path)


async def body_text(page):
    return (await page.locator("body").inner_text()).strip()


async def go_login(page):
    await page.goto(f"{BASE_URL}/login", wait_until="networkidle")


async def password_attempt(page, identifier, password, name):
    await go_login(page)
    await page.locator("input").nth(0).fill(identifier)
    await page.locator("input").nth(1).fill(password)
    await page.get_by_role("button", name="Log In").click()
    await page.wait_for_timeout(2500)
    text = await body_text(page)
    return {
        "name": name,
        "identifier": identifier,
        "url": page.url,
        "body": text[:1000],
        "screenshot": await screenshot(page, name),
        "success": "Dashboard" in text or "dashboard" in page.url.lower(),
    }


async def start_email_otp(page, identifier, name):
    await go_login(page)
    await page.get_by_text("Login with OTP").click()
    await page.locator("input").first.fill(identifier)
    await page.get_by_text("Send OTP").click()
    await page.wait_for_timeout(700)
    await page.get_by_text("Email OTP").click()
    await page.get_by_text("Send OTP").click()
    await page.wait_for_timeout(2000)
    return {
        "name": name,
        "identifier": identifier,
        "body": (await body_text(page))[:1000],
        "screenshot": await screenshot(page, name),
    }


async def verify_otp(page, otp, name):
    inputs = await page.locator("input").all()
    for index, element in enumerate(inputs[:6]):
        await element.fill(otp[index])
    await page.get_by_text("Verify").click()
    await page.wait_for_timeout(1600)
    return {
        "name": name,
        "otp_used": otp,
        "body": (await body_text(page))[:1000],
        "screenshot": await screenshot(page, name),
    }


async def empty_submit(page):
    await go_login(page)
    await page.get_by_role("button", name="Log In").click()
    await page.wait_for_timeout(1000)
    return {
        "name": "TC-NEG-empty-fields",
        "body": (await body_text(page))[:1000],
        "screenshot": await screenshot(page, "TC-NEG-empty-fields"),
    }


async def invalid_format(page):
    await go_login(page)
    await page.locator("input").nth(0).fill("' OR '1'='1")
    await page.locator("input").nth(1).fill("anything")
    await page.get_by_role("button", name="Log In").click()
    await page.wait_for_timeout(2000)
    return {
        "name": "TC-NEG-sql-like-input",
        "body": (await body_text(page))[:1000],
        "screenshot": await screenshot(page, "TC-NEG-sql-like-input"),
    }


async def main():
    ensure_dirs()
    results = {
        "started_at": now(),
        "constraints_followed": [
            "Used only documented test usernames/emails/phones.",
            "Did not create users.",
            "Did not modify roles or permissions.",
            "Did not test SMS OTP.",
            "Did not test WhatsApp OTP.",
            "Did not modify modules outside Login Settings.",
            "Did not rewrite passwords, OTP hashes, or authentication settings.",
        ],
        "database_snapshot": {},
        "api": [],
        "ui": [],
        "network": [],
        "video_files": [],
    }

    results["database_snapshot"]["active_login_settings"] = db_fetch(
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
        ORDER BY ls_id DESC
        LIMIT 1
        """
    )
    results["database_snapshot"]["test_accounts"] = db_fetch(
        """
        SELECT u.user_id, u.username, u.email, u.status, u.failed_login_attempts,
               u.failed_captcha_attempts, u.login_blocked_until,
               d.ud_phone_number, d.ud_ldap_flag, d.ud_ldap_id
        FROM users u
        LEFT JOIN user_details d ON d.ud_user_id = u.user_id
        WHERE u.user_id IN (1,2,3)
        ORDER BY u.user_id
        """
    )
    results["database_snapshot"]["totp_enabled_test_accounts"] = db_fetch(
        "SELECT uts_user_id, uts_enabled, uts_created_at, uts_last_used_at FROM user_totp_secrets WHERE uts_user_id IN (1,2,3)"
    )

    for call in [
        ("GET", "/pre-login", None),
        ("GET", "/login-settings", None),
        ("GET", "/ldap-config", None),
        ("POST", "/send-otp", {"identifier": "not-an-account", "otp_channel": "email", "purpose": "login_primary"}),
        ("POST", "/verify-otp", {"identifier": "test-general", "otp": "000000", "purpose": "login_primary"}),
    ]:
        results["api"].append(call_api(*call))

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        context = await browser.new_context(
            ignore_https_errors=True,
            viewport={"width": 1280, "height": 720},
            record_video_dir=str(VIDEOS),
            record_video_size={"width": 1280, "height": 720},
        )
        page = await context.new_page()

        def log_request(request):
            if "kong-hoshi3" in request.url:
                results["network"].append(
                    {
                        "type": "request",
                        "method": request.method,
                        "url": request.url,
                        "post_data": request.post_data,
                    }
                )

        def log_response(response):
            if "kong-hoshi3" in response.url:
                results["network"].append(
                    {"type": "response", "status": response.status, "url": response.url}
                )

        page.on("request", log_request)
        page.on("response", log_response)

        await go_login(page)
        results["ui"].append(
            {
                "name": "initial-login-page",
                "body": (await body_text(page))[:1000],
                "screenshot": await screenshot(page, "initial-login-page"),
            }
        )
        results["ui"].append(await empty_submit(page))
        results["ui"].append(await invalid_format(page))
        results["ui"].append(await password_attempt(page, ACCOUNTS["general"]["email"], "123456", "TC-01-email-password"))
        results["ui"].append(await password_attempt(page, ACCOUNTS["general"]["phone"], "123456", "TC-02-phone-password"))
        results["ui"].append(await password_attempt(page, ACCOUNTS["manager"]["username"], "123456", "TC-03-username-password"))
        results["ui"].append(await password_attempt(page, ACCOUNTS["manager"]["username"], "wrong-password", "TC-04-invalid-password"))

        results["ui"].append(await start_email_otp(page, ACCOUNTS["manager"]["username"], "TC-05-email-otp-start"))
        results["ui"].append(await verify_otp(page, "111111", "TC-06-invalid-otp-attempt-1"))
        results["ui"].append(await verify_otp(page, "222222", "TC-08-max-otp-attempts"))

        await context.close()
        await browser.close()

    results["database_snapshot"]["post_test_accounts"] = db_fetch(
        """
        SELECT u.user_id, u.username, u.email, u.status, u.failed_login_attempts,
               u.failed_captcha_attempts, u.login_blocked_until,
               d.ud_phone_number, d.ud_ldap_flag, d.ud_ldap_id
        FROM users u
        LEFT JOIN user_details d ON d.ud_user_id = u.user_id
        WHERE u.user_id IN (1,2,3)
        ORDER BY u.user_id
        """
    )
    results["database_snapshot"]["latest_otp_records"] = db_fetch(
        """
        SELECT ov_id, ov_user_id, ov_identifier, ov_attempts, ov_max_attempts,
               ov_created_at, ov_expires_at,
               TIMESTAMPDIFF(SECOND, ov_created_at, ov_expires_at) AS ttl_seconds,
               ov_is_used, ov_purpose, ov_channel
        FROM otp_verifications
        WHERE ov_user_id IN (1,2,3)
        ORDER BY ov_id DESC
        LIMIT 8
        """
    )

    for video in VIDEOS.glob("*.webm"):
        results["video_files"].append(str(video))

    results["finished_at"] = now()
    result_path = REPORTS / "auth_test_results.json"
    result_path.write_text(json.dumps(results, indent=2, default=str))
    print(result_path)


if __name__ == "__main__":
    asyncio.run(main())
