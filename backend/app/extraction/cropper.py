from base64 import b64encode
from io import BytesIO
from math import ceil

from PIL import Image, ImageOps

from ..schemas.prescription import BoundingBox


MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000


def load_image(data: bytes) -> Image.Image:
    with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as source:
        if source.width * source.height > MAX_IMAGE_PIXELS or getattr(source, "is_animated", False):
            raise ValueError("Unsupported image dimensions or frame count")
        oriented = ImageOps.exif_transpose(source).convert("RGBA")
        image = Image.new("RGB", oriented.size, "white")
        image.paste(oriented, mask=oriented.getchannel("A"))
        return image


def jpeg_bytes(image: Image.Image) -> bytes:
    with BytesIO() as output:
        image.save(output, format="JPEG", quality=90)
        return output.getvalue()


def review_preview_base64(image: Image.Image) -> str:
    with image.copy() as preview:
        preview.thumbnail((1600, 1600))
        return b64encode(jpeg_bytes(preview)).decode("ascii")


def crop_base64(image: Image.Image, box: BoundingBox) -> str:
    if box.xmin >= box.xmax or box.ymin >= box.ymax:
        raise ValueError("Bounding box has zero or negative area")
    if (box.xmax - box.xmin) * (box.ymax - box.ymin) > 500_000:
        raise ValueError("Bounding box is too large for a medicine line")
    width, height = image.size
    bounds = (
        box.xmin * width // 1000,
        box.ymin * height // 1000,
        ceil(box.xmax * width / 1000),
        ceil(box.ymax * height / 1000),
    )
    with image.crop(bounds) as crop:
        crop.thumbnail((1600, 800))
        return b64encode(jpeg_bytes(crop)).decode("ascii")
