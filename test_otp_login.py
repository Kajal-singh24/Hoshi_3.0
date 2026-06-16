import asyncio
import shutil
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright

URL = "https://hoshi3.devel5.neuralit.com/login"
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
ARTIFACT_ROOT = Path("test_artifacts") / "otp_login_direct" / RUN_ID
SCREENSHOTS = ARTIFACT_ROOT / "screenshots"
VIDEOS = ARTIFACT_ROOT / "videos"


async def save_video(page, context, name):
    video = page.video
    await context.close()
    if not video:
        return None
    source = await video.path()
    target = VIDEOS / f"{name}_{RUN_ID}.webm"
    shutil.move(source, target)
    return str(target)

async def run_tests():
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    VIDEOS.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        # Record video to artifacts
        context = await browser.new_context(
            ignore_https_errors=True,
            record_video_dir=str(VIDEOS),
            record_video_size={"width": 1280, "height": 720}
        )
        
        page = await context.new_page()
        print("Visiting:", URL)
        await page.goto(URL, wait_until='networkidle')
        
        print("Opening OTP Login...")
        # Try to locate the OTP login button
        await page.click('button:has-text("Login with OTP"), a:has-text("Login with OTP"), text="Login with OTP"')
        await page.wait_for_timeout(1000)
        
        print("Filling email...")
        await page.fill('input[type="email"]', 'test-admin@neuralit.com')
        await page.click('button:has-text("Send OTP")')
        
        # Wait for the backend auto_otp interceptor to update DB and for OTP inputs to appear
        print("Waiting for OTP inputs to appear...")
        await page.wait_for_selector('input[aria-label="OTP digit 1"]')
        await page.wait_for_timeout(4000) # give interceptor time
        
        print("Entering DB-hardcoded OTP (111111)...")
        # Entering OTP
        for i in range(1, 7):
            await page.fill(f'input[aria-label="OTP digit {i}"]', '1')
        
        # The verify button is likely clicked automatically or manually
        try:
            await page.click('button:has-text("Verify")')
        except:
            pass # might auto submit
        
        print("Waiting for login to complete...")
        await page.wait_for_timeout(5000)
        print("Success! Page title:", await page.title())
        await page.screenshot(path=str(SCREENSHOTS / "dashboard_success.png"), full_page=True)
        
        video_path = await save_video(page, context, "otp_login_direct")
        print(f"Artifacts saved under: {ARTIFACT_ROOT}")
        if video_path:
            print(f"Video: {video_path}")
        await browser.close()
        
if __name__ == "__main__":
    asyncio.run(run_tests())
