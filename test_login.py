import asyncio
import shutil
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright

URL = "https://hoshi3.devel5.neuralit.com"
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
ARTIFACT_ROOT = Path("test_artifacts") / "otp_login" / RUN_ID
SCREENSHOTS = ARTIFACT_ROOT / "screenshots"
VIDEOS = ARTIFACT_ROOT / "videos"


async def screenshot(page, name):
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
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

async def run_tests():
    VIDEOS.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            ignore_https_errors=True,
            record_video_dir=str(VIDEOS),
            record_video_size={"width": 1280, "height": 720},
        )
        
        page = await context.new_page()
        try:
            print("Visiting:", URL)
            await page.goto(URL + "/login", wait_until='networkidle')
            
            print("Clicking Login with OTP...")
            await page.get_by_text("Login with OTP").click()
            
            print("Entering email/username...")
            await page.locator('input[type="text"], input[name="identifier"]').first.fill('test-general')
            await page.get_by_text("Send OTP").click()
            
            print("Waiting for channel selection screen...")
            await page.wait_for_timeout(2000)
            print("Clicking Send OTP again to confirm channel...")
            await page.locator("button:has-text('Send OTP')").last.click(force=True)
            
            print("Waiting for OTP inputs to appear...")
            try:
                await page.wait_for_selector("text='Enter OTP'", state='visible', timeout=10000)
            except Exception:
                print("Failed to find 'Enter OTP'. Taking fallback screenshot.")
                await screenshot(page, "failed_to_find_inputs")
                print("PAGE TEXT:", await page.locator("body").inner_text())
                return
            
            print("Waiting 5 seconds for interceptor to update hash...")
            await page.wait_for_timeout(5000)
            
            print("Filling OTP digits...")
            inputs = await page.locator('input').all()
            for i in range(min(6, len(inputs))):
                try:
                    await inputs[i].fill('1')
                except Exception:
                    pass
                
            print("Clicking Verify...")
            await page.get_by_text("Verify").click()
            await page.wait_for_timeout(5000)
            await screenshot(page, "otp_login_result")
            print("Current URL:", page.url)
            content = await page.content()
            if "Dashboard" in content or "admin" in content.lower():
                print("Login successful!")
            else:
                print(f"Login failed or still on login page. Inspect {SCREENSHOTS / 'otp_login_result.png'}")
        finally:
            video_path = await save_video(page, context, "otp_login")
            print(f"Artifacts saved under: {ARTIFACT_ROOT}")
            if video_path:
                print(f"Video: {video_path}")
            await browser.close()
        
if __name__ == "__main__":
    asyncio.run(run_tests())
