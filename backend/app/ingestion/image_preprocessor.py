
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps


def preprocess_image(
    image_source,
    upscale_factor: float = 1.5,
    enhance_contrast: bool = True,
    sharpen: bool = True,
) -> np.ndarray:
    """
    Prepare a document image for OCR.

    Accepts:
      - An image file path
      - A PIL Image
      - A NumPy image array

    Returns an RGB NumPy array.
    """

    if isinstance(image_source, np.ndarray):
        image = Image.fromarray(image_source)

    elif isinstance(image_source, Image.Image):
        image = image_source.copy()

    else:
        path = Path(image_source)

        if not path.exists():
            raise FileNotFoundError(
                f"Image not found: {image_source}"
            )

        image = Image.open(path)

    image = ImageOps.exif_transpose(image)
    image = image.convert("RGB")

    # Upscale small document images for improved recognition.
    if upscale_factor > 1:
        width, height = image.size

        image = image.resize(
            (
                int(width * upscale_factor),
                int(height * upscale_factor),
            ),
            Image.Resampling.LANCZOS,
        )

    # Improve contrast without applying aggressive thresholding.
    if enhance_contrast:
        image = ImageEnhance.Contrast(image).enhance(1.35)

    # Improve text edges.
    if sharpen:
        image = image.filter(
            ImageFilter.UnsharpMask(
                radius=1.5,
                percent=130,
                threshold=3,
            )
        )

    return np.asarray(image, dtype=np.uint8)
