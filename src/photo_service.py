"""Processamento de evidências fotográficas (anexo do PC + câmera) com carimbo e SHA-256."""

from __future__ import annotations

from datetime import datetime
import os
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageOps

from src.config import PHOTOS_DIR
from src.security import compute_file_sha256

MAX_DIMENSION = 1400
JPEG_QUALITY = 85


def _load_stamp_font(size: int = 20):
    for candidate in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    return ImageFont.load_default()


def process_and_save_photo(
    source_path: str,
    inspection_id: int,
    item_code: str,
    sector: str = "",
    captured_at: Optional[str] = None,
    apply_stamp: bool = True,
) -> Tuple[str, str, int, str]:
    """Redimensiona, aplica carimbo discreto (data/hora + setor), salva em dados_locais/fotos e retorna
    (dest_path, sha256_hex, file_size, captured_at_str).
    """
    os.makedirs(PHOTOS_DIR, exist_ok=True)
    ts_display = captured_at or datetime.now().strftime("%d/%m/%Y %H:%M")
    ts_file = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    safe_item = "".join(ch if ch.isalnum() else "_" for ch in (item_code or "item"))
    dest_name = f"insp{inspection_id}_{safe_item}_{ts_file}.jpg"
    dest_path = os.path.join(PHOTOS_DIR, dest_name)

    with Image.open(source_path) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        elif img.mode == "L":
            img = img.convert("RGB")

        w, h = img.size
        if max(w, h) > MAX_DIMENSION:
            scale = MAX_DIMENSION / float(max(w, h))
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)

        if apply_stamp:
            img = _stamp_image(img, ts_display, sector.strip())

        img.save(dest_path, format="JPEG", quality=JPEG_QUALITY, optimize=True)

    file_hash = compute_file_sha256(dest_path)
    file_size = os.path.getsize(dest_path)
    return dest_path, file_hash, file_size, ts_display


def _stamp_image(img: Image.Image, ts_display: str, sector: str) -> Image.Image:
    """Adiciona faixa semitransparente discreta no rodapé com data/hora e setor."""
    base = img.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    w, h = base.size
    font_size = max(14, min(26, int(w * 0.022)))
    font = _load_stamp_font(font_size)

    stamp_text = f"Data/Hora: {ts_display}"
    if sector:
        stamp_text += f"  |  Setor: {sector}"

    bar_h = font_size + 18
    draw.rectangle([(0, h - bar_h), (w, h)], fill=(15, 23, 42, 175))
    draw.text((14, h - bar_h + 8), stamp_text, fill=(255, 255, 255, 245), font=font)

    return Image.alpha_composite(base, overlay).convert("RGB")


def has_opencv_camera() -> bool:
    try:
        import cv2  # noqa: F401
        return True
    except Exception:
        return False
