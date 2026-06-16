import asyncio
import shutil
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright
import sys

URL = "https://hoshi3.devel5.neuralit.com"
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
ARTIFACT_ROOT = Path("test_artifacts") / "password_login" / RUN_ID
SCREENSHOTS = ARTIFACT_ROOT / "screenshots"
VIDEOS = ARTIFACT_ROOT / "videos"


def safe_name(value):
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in value).strip("_")


async def save_video(page, context, name):
    video = page.video
    await context.close()
    if not video:
        return None
    source = await video.path()
    target = VIDEOS / f"{safe_name(name)}_{RUN_ID}.webm"
    shutil.move(source, target)
    return str(target)

async def test_password_login(identifier, password, expected_success=True):
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    VIDEOS.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            ignore_https_errors=True,
            record_video_dir=str(VIDEOS),
            record_video_size={"width": 1280, "height": 720},
        )
        
        page = await context.new_page()
        print(f"Testing {identifier} with password {password}")
        await page.goto(URL + "/login", wait_until='networkidle')
        
        # In Hoshi, the login fields are usually visible by default as password login
        # However, let's type into the identifier and password fields
        try:
            await page.locator('input[type="text"], input[name="identifier"], input[placeholder="name@company.com"]').first.fill(identifier)
            await page.locator('input[type="password"], input[name="password"]').first.fill(password)
            
            await page.get_by_role("button", name="Log in").click()
        except Exception as e:
            # Maybe the button text is different
            print("Failed to click standard login, trying 'Sign in' or similar")
            try:
                 await page.locator("button[type='submit']").click()
            except Exception as e:
                 print("Could not find submit button", e)
                 await save_video(page, context, identifier)
                 await browser.close()
                 return False

        await page.wait_for_timeout(3000)
        content = await page.content()
        url = page.url
        print("Final URL:", url)
        
        success = False
        if "dashboard" in url.lower() or "Dashboard" in content:
            success = True
            
        print(f"Login success: {success} (Expected: {expected_success})")
        result_screenshot = SCREENSHOTS / f"{safe_name(identifier)}_password_result.png"
        await page.screenshot(path=str(result_screenshot), full_page=True)
        print(f"Captured screenshot: {result_screenshot}")
        
        if success != expected_success:
            screenshot_path = SCREENSHOTS / f"{safe_name(identifier)}_failed_password_test.png"
            await page.screenshot(path=str(screenshot_path), full_page=True)
            print(f"Mismatch! Captured screenshot: {screenshot_path}")
            
        video_path = await save_video(page, context, identifier)
        print(f"Artifacts saved under: {ARTIFACT_ROOT}")
        if video_path:
            print(f"Video: {video_path}")
        await browser.close()
        return success

if __name__ == "__main__":
    asyncio.run(test_password_login('test-general@neuralit.com', '123456'))
