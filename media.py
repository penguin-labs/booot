"""Strictly bounded image uploads; store re-encoded pixels, not untrusted originals."""
import asyncio
import io

import discord
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD = 8_000_000
MAX_PIXELS = 16_000_000

def pack_image(original):
    if len(original)>MAX_UPLOAD:
        raise ValueError("Upload up to 8 MB.")
    try:
        with Image.open(io.BytesIO(original)) as img:
            if img.width*img.height>MAX_PIXELS or min(img.size)<16:
                raise ValueError("Image dimensions aren't supported.")
            if img.format not in ("PNG","JPEG","WEBP","GIF"):
                raise ValueError("Supported images: PNG, JPG, WebP or GIF.")
            img=ImageOps.exif_transpose(img)
            if getattr(img,"is_animated",False):
                img.seek(0)
            img=img.convert("RGB")
            img.thumbnail((1280,1280),Image.Resampling.LANCZOS)
            for quality in (86,77,65,52):
                out=io.BytesIO()
                img.save(out,format="JPEG",quality=quality,optimize=True,progressive=True)
                if out.tell()<=1_900_000:
                    return out.getvalue()
    except (OSError,UnidentifiedImageError,Image.DecompressionBombError) as e:
        raise ValueError("Could not read that image.") from e
    raise ValueError("Image is too complex to store.")

async def from_attachment(a:discord.Attachment|None):
    if a is None:
        return None
    if a.size>MAX_UPLOAD:
        raise ValueError("Upload up to 8 MB.")
    if a.content_type and not a.content_type.startswith("image/"):
        raise ValueError("Please attach a photo, not another file type.")
    try:
        raw=await asyncio.wait_for(a.read(),timeout=18)
    except (TimeoutError,discord.HTTPException) as e:
        raise ValueError("Download failed. Try uploading again.") from e
    return await asyncio.to_thread(pack_image,raw)
