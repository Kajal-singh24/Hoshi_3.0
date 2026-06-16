import asyncio
from playwright.async_api import async_playwright

URL = "https://hoshi3.devel5.neuralit.com/login"

async def extract_page():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(ignore_https_errors=True)
        page = await context.new_page()
        await page.goto(URL, wait_until='networkidle')
        await page.wait_for_timeout(2000)
        # print out all text and buttons
        print("Page Title:", await page.title())
        content = await page.evaluate("document.body.innerText")
        print("Page Text:\n", content)
        await browser.close()

if __name__ == "__main__":
    asyncio.run(extract_page())
