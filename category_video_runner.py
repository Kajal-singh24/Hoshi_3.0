import asyncio
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

import final_auth_full_run as base
from playwright.async_api import async_playwright


CATEGORY_RUNS = Path("final_evidence/category_runs")
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")


def safe_name(name):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_")


def category_dirs(category):
    run_dir = CATEGORY_RUNS / safe_name(category) / RUN_ID
    videos = run_dir / "videos"
    screenshots = run_dir / "screenshots"
    reports = run_dir / "reports"
    for path in [videos, screenshots, reports]:
        path.mkdir(parents=True, exist_ok=True)
    return {"run": run_dir, "videos": videos, "screenshots": screenshots, "reports": reports}


async def save_video(page, context, category):
    video = page.video
    await context.close()
    source = await video.path()
    target = category_dirs(category)["videos"] / f"{safe_name(category)}_{RUN_ID}.webm"
    shutil.move(source, target)
    return str(target)


async def new_page(playwright, category):
    dirs = category_dirs(category)
    browser = await playwright.chromium.launch(headless=True)
    context = await browser.new_context(
        ignore_https_errors=True,
        viewport={"width": 1366, "height": 768},
        record_video_dir=str(dirs["videos"]),
        record_video_size={"width": 1366, "height": 768},
    )
    page = await context.new_page()
    return browser, context, page


async def run_category(playwright, category, fn):
    dirs = category_dirs(category)
    base.SCREENSHOTS = dirs["screenshots"]
    browser, context, page = await new_page(playwright, category)
    try:
        await fn(context, page)
    finally:
        path = await save_video(page, context, category)
        await browser.close()
    manifest = {
        "category": category,
        "run_id": RUN_ID,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "video": path,
        "screenshots": [str(p) for p in sorted(dirs["screenshots"].glob("*.png"))],
    }
    manifest_path = dirs["reports"] / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"{category}: {path}")


async def password_based(context, page):
    base.set_settings(two_fa=True, captcha=False)
    base.clean_counters()
    await base.password_login(context, page, base.USERS["admin"]["email"], base.PASSWORD, "CAT-7.1-email-password", expect_totp=True, totp="AUTO")
    await base.password_login(context, page, base.USERS["admin"]["phone"], base.PASSWORD, "CAT-7.1-phone-password", expect_totp=True, totp="AUTO")
    await base.password_login(context, page, base.USERS["admin"]["username"], base.PASSWORD, "CAT-7.1-username-password", expect_totp=True, totp="AUTO")
    await base.password_login(context, page, base.USERS["manager"]["username"], "Wrong@123", "CAT-7.1-invalid-password")


async def otp_login(context, page):
    base.set_settings(two_fa=True, captcha=False)
    base.clean_counters()
    await base.start_otp(context, page, base.USERS["admin"]["username"], "CAT-7.2-email-otp-start")
    base.set_known_otp(base.USERS["admin"]["username"], attempts=5)
    await base.verify_otp(page, base.KNOWN_OTP, "CAT-7.2-email-otp-success", totp="AUTO")
    await base.start_otp(context, page, base.USERS["manager"]["username"], "CAT-7.2-invalid-otp-start")
    base.set_known_otp(base.USERS["manager"]["username"], attempts=5)
    await base.verify_otp(page, "111111", "CAT-7.2-invalid-otp")
    for otp in ["222222", "333333", "444444", "555555"]:
        await base.verify_otp(page, otp, f"CAT-7.2-max-otp-{otp}")
    await base.start_otp(context, page, base.USERS["admin"]["username"], "CAT-7.2-expired-otp-start")
    base.set_known_otp(base.USERS["admin"]["username"], attempts=5, expired=True)
    await base.verify_otp(page, base.KNOWN_OTP, "CAT-7.2-expired-otp")


async def ldap_login(context, page):
    base.set_settings(two_fa=True, captcha=False)
    base.clean_counters()
    await base.password_login(context, page, base.USERS["admin"]["username"], "WrongLDAP@123", "CAT-7.3-invalid-ldap")
    await base.password_login(context, page, base.USERS["admin"]["email"], "WrongLDAP@123", "CAT-7.3-ldap-email-restriction")
    await base.password_login(context, page, base.USERS["admin"]["phone"], "WrongLDAP@123", "CAT-7.3-ldap-phone-restriction")


async def totp(context, page):
    base.set_settings(two_fa=True, captcha=False)
    base.clean_counters()
    await base.password_login(context, page, base.USERS["admin"]["username"], base.PASSWORD, "CAT-7.4-valid-totp", expect_totp=True, totp="AUTO")
    await base.password_login(context, page, base.USERS["admin"]["username"], base.PASSWORD, "CAT-7.4-invalid-totp", expect_totp=True, totp="000000")
    await base.password_login(context, page, base.USERS["admin"]["username"], base.PASSWORD, "CAT-7.4-skip-totp", expect_totp=True, skip_totp=True)


async def security(context, page):
    base.set_settings(two_fa=False, captcha=False)
    base.clean_counters()
    for idx in range(1, 6):
        await base.password_login(context, page, base.USERS["manager"]["username"], f"WrongBlock{idx}", f"CAT-7.5-max-login-{idx}")
    await base.password_login(context, page, base.USERS["manager"]["username"], base.PASSWORD, "CAT-7.5-block-duration")
    base.set_settings(two_fa=False, captcha=True)
    base.clean_counters()
    for idx in range(1, 4):
        await base.password_login(context, page, base.USERS["general"]["username"], f"CaptchaWrong{idx}", f"CAT-7.5-captcha-trigger-{idx}")
    await base.password_login(context, page, base.USERS["general"]["username"], base.PASSWORD, "CAT-7.5-invalid-missing-captcha")


async def identifier_validation(context, page):
    base.set_settings(two_fa=False, captcha=False, username=False)
    base.clean_counters()
    await base.password_login(context, page, base.USERS["admin"]["username"], base.PASSWORD, "CAT-7.6-disabled-username", expect_totp=True, totp="AUTO")
    base.set_settings(two_fa=False, captcha=False, username=True)
    await base.invalid_format(context, page)


async def combined(context, page):
    base.set_settings(two_fa=True, captcha=False)
    base.clean_counters()
    await base.start_otp(context, page, base.USERS["admin"]["username"], "CAT-7.7-otp-2fa-start")
    base.set_known_otp(base.USERS["admin"]["username"], attempts=5)
    await base.verify_otp(page, base.KNOWN_OTP, "CAT-7.7-otp-2fa-success", totp="AUTO")
    await base.password_login(context, page, base.USERS["admin"]["username"], "WrongLDAP@123", "CAT-7.7-ldap-2fa-unavailable")


async def negative(context, page):
    base.set_settings(two_fa=False, captcha=False)
    base.clean_counters()
    await base.empty_fields(context, page)
    await base.invalid_format(context, page)
    for idx in range(1, 5):
        await base.password_login(context, page, base.USERS["manager"]["username"], f"RapidWrong{idx}", f"CAT-negative-rapid-{idx}")


async def main():
    CATEGORY_RUNS.mkdir(parents=True, exist_ok=True)
    base.set_doc_identifiers()
    base.set_known_password()
    base.set_known_totp_secrets()
    base.clean_counters()

    categories = [
        ("7.1 Password-Based Login", password_based),
        ("7.2 OTP Login Email Only", otp_login),
        ("7.3 LDAP Login", ldap_login),
        ("7.4 Two-Factor Authentication TOTP", totp),
        ("7.5 Security Testing", security),
        ("7.6 Identifier Validation", identifier_validation),
        ("7.7 Combined Flow Testing", combined),
        ("8 Negative Testing", negative),
    ]

    async with async_playwright() as playwright:
        for name, fn in categories:
            await run_category(playwright, name, fn)

    base.clean_counters()
    base.set_settings(two_fa=True, captcha=True)


if __name__ == "__main__":
    asyncio.run(main())
