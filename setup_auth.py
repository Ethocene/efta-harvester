import asyncio
from playwright.async_api import async_playwright

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"

async def run():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(user_agent=UA)
        page = await context.new_page()

        print("Navigate to justice.gov and pass the 18+ gate...")
        await page.goto("https://www.justice.gov/epstein")
        
        input("Press ENTER here once you can see the file list in the browser...")

        await context.storage_state(path="state.json")
        print("Success! state.json created with consistent User-Agent.")
        await browser.close()

asyncio.run(run())