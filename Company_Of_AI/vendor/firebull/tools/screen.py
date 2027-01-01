"""Screenshot tool: saves a PNG of the current browser page of this job."""
from firebull.registry import register


@register(
    "screenshot",
    "Take a PNG screenshot of the browser page this job has open (the whole page by default) and return its file path.",
    {
        "type": "object",
        "properties": {
            "full_page": {"type": "boolean", "description": "Capture the whole page. Default true."},
            "name": {"type": "string", "description": "File name without .png. Optional."},
        },
    },
)
def screenshot(args):
    from firebull.tools import browser

    if not browser.has_page():
        return {"ok": False, "error": "No browser page is open. Use browser action 'open' first."}
    path = browser.take_screenshot(args.get("full_page", True), args.get("name"))
    return {
        "ok": True,
        "image_path": str(path),
        "note": "A built-in vision model looks at this image and tells you what it shows when LLM_VISION=1 (default). The image is also sent to the owner chat.",
    }
