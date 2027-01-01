"""OCR tool: read text from an image (canvas, photo, chart, screenshot)."""
from firebull.registry import register


@register(
    "ocr",
    "Read the text from an image file, like a canvas chart, a photo, a scanned page or a captcha picture. Uses local tesseract when installed, otherwise a built-in vision model. Returns the text only.",
    {
        "type": "object",
        "properties": {
            "image": {"type": "string", "description": "Path of the image file (alias: path)."},
            "path": {"type": "string", "description": "Alias for image: path of the image file."},
        },
        "required": [],
    },
)
def ocr(args):
    from firebull import vision

    image = args.get("image") or args.get("path") or ""
    if not image:
        return {"ok": False, "error": "Give an image path."}
    return vision.ocr(image)
