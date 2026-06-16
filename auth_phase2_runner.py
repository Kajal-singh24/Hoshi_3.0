import asyncio
import json
from datetime import datetime
from pathlib import Path

import bcrypt
import pymysql
import requests
import urllib3
from playwright.async_api import async_playwright


BASE = "https://hoshi3.devel5.neuralit.com"
KONG = "https://kong-hoshi3.devel5.neuralit.com"
DB = {"host": "10.10.0.89", "user": "test-hoshi", "password": "neural123", "database": "hoshi3"}
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_ROOT = Path("test_artifacts_full") / "auth_phase2_runner" / RUN_ID
OUT = RUN_ROOT / "reports" / "phase2_results.json"
SHOT = RUN_ROOT / "screenshots"
VIDEO = RUN_ROOT / "videos"
KNOWN_PASSWORD = "Test@123456"


def conn(dict_cursor=True):
    kw = dict(DB)
    if dict_cursor:
        kw["cursorclass"] = pymysql.cursors.DictCursor
    return pymysql.connect(**kw)


def execute(sql, params=None):
    c = conn()
    try:
        with c.cursor() as cur:
            cur.execute(sql, params or ())
        c.commit()
    finally:
        c.close()


def fetch(sql, params=None):
    c = conn()
    try:
        with c.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()
    finally:
        c.close()


def set_settings(two_fa=False, captcha=False, username=True, phone=True, email=True):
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


def set_known_passwords():
    h = bcrypt.hashpw(KNOWN_PASSWORD.encode(), bcrypt.gensalt(rounds=12)).decode()
    execute("UPDATE users SET hashed_password=%s, failed_login_attempts=0, failed_captcha_attempts=0, login_blocked_until=NULL WHERE user_id IN (1,2,3)", (h,))
    return h[:12]


async def body(page):
    return (await page.locator("body").inner_text()).strip()


async def screenshot(page, name):
    p = SHOT / f"{name}.png"
    await page.screenshot(path=str(p), full_page=True)
    return str(p)


async def password_case(pw, identifier, password, name):
    browser = await pw.chromium.launch(headless=True)
    ctx = await browser.new_context(ignore_https_errors=True, viewport={"width": 1366, "height": 768}, record_video_dir=str(VIDEO), record_video_size={"width": 1366, "height": 768})
    page = await ctx.new_page()
    error = None
    try:
        await page.goto(f"{BASE}/login", wait_until="networkidle")
        await page.wait_for_selector("input", timeout=8000)
        await page.locator("input").nth(0).fill(identifier)
        await page.locator("input").nth(1).fill(password)
        await page.get_by_role("button", name="Log In").click()
        await page.wait_for_timeout(2500)
    except Exception as exc:
        error = repr(exc)
    text = await body(page)
    result = {"id": name, "identifier": identifier, "url": page.url, "body": text[:1500], "success": "dashboard" in page.url.lower() or "Dashboard" in text, "error": error, "screenshot": await screenshot(page, name)}
    await ctx.close()
    await browser.close()
    return result


async def main():
    SHOT.mkdir(parents=True, exist_ok=True)
    VIDEO.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    results = {"started_at": datetime.now().isoformat(timespec="seconds"), "scenarios": [], "api": [], "db": {}}
    try:
        results["db"]["password_hash_prefix"] = set_known_passwords()

        async with async_playwright() as pw:
            set_settings(two_fa=False, captcha=False)
            results["scenarios"].append(await password_case(pw, "test-general@neuralit.com", KNOWN_PASSWORD, "PH2-TC-01-email-password-fresh"))
            results["scenarios"].append(await password_case(pw, "9999999992", KNOWN_PASSWORD, "PH2-TC-02-phone-password-fresh"))
            results["scenarios"].append(await password_case(pw, "test-manager", KNOWN_PASSWORD, "PH2-TC-03-username-password-fresh"))
            results["scenarios"].append(await password_case(pw, "test-manager", "wrong-password", "PH2-TC-04-invalid-password-fresh"))

            set_settings(two_fa=True, captcha=False)
            results["scenarios"].append(await password_case(pw, "test-admin", KNOWN_PASSWORD, "PH2-TC-12-14-2fa-bypass-check"))
            urllib3.disable_warnings()
            headers = {"X-Tenant-Domain": "hoshi3.devel5.neuralit.com", "Accept": "application/json", "Content-Type": "application/json"}
            r = requests.post(f"{KONG}/verify-totp", headers=headers, json={"identifier": "test-admin", "totp": "000000"}, verify=False, timeout=20)
            results["api"].append({"id": "PH2-TC-13-invalid-totp-api", "status": r.status_code, "body": r.text[:1000]})

            set_settings(two_fa=False, captcha=False)
            execute("UPDATE users SET failed_login_attempts=0, failed_captcha_attempts=0, login_blocked_until=NULL WHERE user_id=3")
            for i in range(1, 6):
                results["scenarios"].append(await password_case(pw, "test-manager", f"wrong-{i}", f"PH2-TC-15-max-login-attempt-{i}"))
            results["scenarios"].append(await password_case(pw, "test-manager", KNOWN_PASSWORD, "PH2-TC-16-block-duration"))
            results["db"]["post_block_user3"] = fetch("SELECT user_id, failed_login_attempts, login_blocked_until FROM users WHERE user_id=3")

            execute("UPDATE users SET failed_login_attempts=0, failed_captcha_attempts=0, login_blocked_until=NULL WHERE user_id=3")
            set_settings(two_fa=False, captcha=False, username=False)
            results["scenarios"].append(await password_case(pw, "test-manager", KNOWN_PASSWORD, "PH2-TC-20-disabled-username"))

            set_settings(two_fa=False, captcha=True, username=True, phone=True, email=True)
            r = requests.get(f"{KONG}/pre-login", headers={"X-Tenant-Domain": "hoshi3.devel5.neuralit.com"}, verify=False, timeout=20)
            results["api"].append({"id": "PH2-TC-17-captcha-config-probe", "status": r.status_code, "body": r.text[:1000]})
    finally:
        execute("UPDATE users SET failed_login_attempts=0, failed_captcha_attempts=0, login_blocked_until=NULL WHERE user_id IN (1,2,3)")
        results["db"]["final_accounts"] = fetch("SELECT user_id, username, email, failed_login_attempts, failed_captcha_attempts, login_blocked_until FROM users WHERE user_id IN (1,2,3)")
        results["finished_at"] = datetime.now().isoformat(timespec="seconds")
        results["videos"] = [str(p) for p in VIDEO.glob("*.webm")]
        OUT.write_text(json.dumps(results, indent=2, default=str))
        print(OUT)


if __name__ == "__main__":
    asyncio.run(main())
