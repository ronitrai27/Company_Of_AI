"""See tool: a built-in vision model looks at an image file and answers about it."""
from firebull.registry import register


@register(
    "see",
    "Look at an image file (screenshot, photo) with a built-in vision model and get a description. Give a specific question when you need one detail, like 'is the form filled?' or 'what is the price?'.",
    {
        "type": "object",
        "properties": {
            "image": {"type": "string", "description": "Path of the image file, e.g. the image_path a screenshot gave you (alias: path)."},
            "path": {"type": "string", "description": "Alias for image."},
            "question": {"type": "string", "description": "What you want to know about the image. Optional."},
        },
        "required": [],
    },
)
def see(args):
    from firebull import vision

    if not vision.enabled():
        return {"ok": False, "error": "Vision is off (LLM_VISION=0). Use browser action 'text' for the page content."}
    image = args.get("image") or args.get("path") or ""
    if not image:
        return {"ok": False, "error": "Give an image path."}
    return vision.describe(image, args.get("question") or "")
