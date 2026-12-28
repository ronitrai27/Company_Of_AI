import asyncio

from playwright.async_api import async_playwright


async def main():
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            "/home/user/chrome-profile", headless=False, viewport=None,
            args=["--remote-debugging-port=9222", "--no-first-run", "--start-maximized",
                  "--disable-blink-features=AutomationControlled", "--disable-quic"])
        if not ctx.pages:
            await ctx.new_page()
        await asyncio.Event().wait()

asyncio.run(main())
