"""Preprocessing: decode, orient, resize, denoise and normalise a photo."""

from __future__ import annotations

from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageOps

from .context import Context


class UnreadableImageError(ValueError):
    """Raised when uploaded bytes are not a decodable image."""


def decode_image(data: bytes) -> np.ndarray:
    """Decode arbitrary image bytes to an EXIF-corrected RGB array."""
    try:
        pil = Image.open(BytesIO(data))
        pil = ImageOps.exif_transpose(pil)
        if pil.mode in ("RGBA", "LA", "P"):
            pil = pil.convert("RGBA")
            background = Image.new("RGB", pil.size, (255, 255, 255))
            background.paste(pil, mask=pil.split()[-1])
            pil = background
        else:
            pil = pil.convert("RGB")
    except Exception as exc:  # noqa: BLE001 - any decoder failure is a 422
        raise UnreadableImageError("The file could not be read as an image.") from exc
    return np.array(pil)


def preprocess(image: np.ndarray, long_edge: int = 1024) -> tuple[np.ndarray, tuple[int, int]]:
    """Resize to a workable resolution and reduce sensor noise.

    Returns the processed RGB image and the original ``(width, height)``.
    """
    original_size = (int(image.shape[1]), int(image.shape[0]))
    h, w = image.shape[:2]
    scale = min(1.0, float(long_edge) / max(h, w))
    if scale < 1.0:
        resized = cv2.resize(
            image,
            (max(1, round(w * scale)), max(1, round(h * scale))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        resized = image.copy()

    # Mild edge-preserving denoise; keeps line art stable on phone photos.
    denoised = cv2.fastNlMeansDenoisingColored(resized, None, 4, 4, 7, 21)

    # Gentle contrast normalisation so dark photos do not collapse to one tone.
    lab = cv2.cvtColor(denoised, cv2.COLOR_RGB2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(8, 8))
    l_chan = clahe.apply(l_chan)
    balanced = cv2.cvtColor(cv2.merge([l_chan, a_chan, b_chan]), cv2.COLOR_LAB2RGB)
    return balanced, original_size


def build_context(
    image: np.ndarray,
    *,
    original_size: tuple[int, int] | None = None,
    subject_type: str = "auto",
    style: str = "pencil",
    include_colour: bool = True,
    step_count: int = 10,
) -> Context:
    return Context(
        image=image,
        original_size=original_size or (image.shape[1], image.shape[0]),
        subject_type=subject_type,
        style=style,
        include_colour=include_colour,
        step_count=step_count,
        meta={"photo_size": [int(image.shape[1]), int(image.shape[0])]},
    )


def encode_jpeg(image: np.ndarray, quality: int = 88) -> bytes:
    success, buf = cv2.imencode(".jpg", cv2.cvtColor(image, cv2.COLOR_RGB2BGR), [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not success:
        raise RuntimeError("Could not encode image as JPEG")
    return buf.tobytes()
