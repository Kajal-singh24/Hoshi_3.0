import asyncio
import shutil
from datetime import datetime
from pathlib import Path

import bcrypt
from playwright.async_api import async_playwright
import pymysql

import os
from dotenv import load_dotenv

# Load variables from .env file
load_dotenv()

DB_HOST = os.getenv("DB_HOST")
DB_USER = os.getenv("DB_USER")
DB_PASS = os.getenv("DB_PASS")
DB_NAME = os.getenv("DB_NAME")

URL = os.getenv("URL")
LOGIN_URL = os.getenv("LOGIN_URL")
PASSWORD = os.getenv("PASSWORD")

RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
RUN_CATEGORY = "login_flow"
ARTIFACT_ROOT = Path("test_artifacts") / RUN_CATEGORY / RUN_ID
SCREENSHOTS = ARTIFACT_ROOT / "screenshots"
VIDEOS = ARTIFACT_ROOT / "videos"

results = []

def log_result(tc, status, msg=""):
    print(f"{tc}: {status} - {msg}")
    results.append({"tc": tc, "status": status, "msg": msg})

def ensure_artifact_dirs():
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    VIDEOS.mkdir(parents=True, exist_ok=True)

async def screenshot(page, name):
    path = SCREENSHOTS / f"{name}.png"
    await page.screenshot(path=str(path), full_page=True)
    return str(path)

async def save_video(page, context, name):
    video = page.video
    await context.close()
    if not video:
        return None
    source = await video.path()
    target = VIDEOS / f"{name}_{RUN_ID}.webm"
    shutil.move(source, target)
    return str(target)

def get_db_conn():
    return pymysql.connect(host=DB_HOST, user=DB_USER, password=DB_PASS, database=DB_NAME)

def get_otp(email):
    conn = get_db_conn()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute('''
                SELECT otp_code FROM otp_verifications 
                WHERE identifier = %s ORDER BY created_at DESC LIMIT 1
            ''', (email,))
            row = cursor.fetchone()
            if row:
                return row['otp_code']
    finally:
        conn.close()
    return None

def reset_attempts():
    conn = get_db_conn()
    try:
        with conn.cursor() as cursor:
            cursor.execute('UPDATE users SET failed_login_attempts=0, login_blocked_until=NULL')
        conn.commit()
    finally:
        conn.close()

def set_known_password():
    password_hash = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=12)).decode()
    conn = get_db_conn()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                'UPDATE users SET hashed_password=%s, status=1 WHERE email=%s',
                (password_hash, 'test-admin@neuralit.com'),
            )
        conn.commit()
    finally:
        conn.close()

def set_basic_login_settings():
    conn = get_db_conn()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                '''
                UPDATE login_settings
                SET ls_allow_email=1, ls_allow_phone=1, ls_allow_username=1,
                    ls_enable_password_login=1, ls_enable_otp_login=1, ls_enable_ldap_login=1,
                    ls_enable_2fa=0, ls_enable_captcha=0
                WHERE ls_active=1 OR ls_active_unique=1
                '''
            )
        conn.commit()
    finally:
        conn.close()

async def run_tests():
    ensure_artifact_dirs()
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            ignore_https_errors=True,
            viewport={"width": 1366, "height": 768},
            record_video_dir=str(VIDEOS),
            record_video_size={"width": 1366, "height": 768},
        )
        
        # TC-01: Login using Email + Password
        set_basic_login_settings()
        set_known_password()
        reset_attempts()
        page = await context.new_page()
        video_path = None
        try:
            await page.goto(LOGIN_URL, wait_until='networkidle')
            await page.wait_for_selector("input", timeout=15000)
            await page.locator("input").nth(0).fill('test-admin@neuralit.com')
            await page.locator("input").nth(1).fill(PASSWORD)
            await page.locator("button[type='submit']").click()
            await page.wait_for_selector('text=Dashboard', timeout=5000)
            await screenshot(page, "TC-01-email-password-pass")
            log_result("TC-01", "Pass", "Email login successful")
        except Exception as e:
            await screenshot(page, "TC-01-email-password-fail")
            log_result("TC-01", "Fail", str(e))
        finally:
            video_path = await save_video(page, context, "TC-01-email-password")
            print(f"Artifacts saved under: {ARTIFACT_ROOT}")
            if video_path:
                print(f"Video: {video_path}")

        # We will write out the rest of the script via multiple edits to avoid blocking.
        await browser.close()
        
if __name__ == "__main__":
    asyncio.run(run_tests())
