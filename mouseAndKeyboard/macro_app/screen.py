"""감시 영역 캡처와 기준 화면 비교."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageGrab


def grab_region(x: int, y: int, width: int, height: int) -> Image.Image:
    if sys.platform == "darwin":
        from macro_app.mac_screen import grab_region as grab_mac_region

        return grab_mac_region(x, y, width, height)
    width = max(1, int(width))
    height = max(1, int(height))
    left = int(x)
    top = int(y)
    image = ImageGrab.grab(
        bbox=(left, top, left + width, top + height),
        all_screens=True,
    )
    return image.convert("RGB")


def save_reference(path: Path, x: int, y: int, width: int, height: int) -> tuple[int, int]:
    image = grab_region(x, y, width, height)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG")
    return image.size


def load_reference(path: Path) -> Image.Image:
    with Image.open(path) as image:
        return image.convert("RGB")


def mean_channel_diff(current: Image.Image, reference: Image.Image) -> float:
    left = current.convert("RGB")
    right = reference.convert("RGB")
    if left.size != right.size:
        raise ValueError(
            "크기가 다릅니다. "
            f"기준 {right.size[0]}x{right.size[1]}, 현재 {left.size[0]}x{left.size[1]}"
        )
    diff = ImageChops.difference(left, right)
    histogram = diff.histogram()
    pixels = left.size[0] * left.size[1]
    if pixels == 0:
        return 0.0
    total = 0
    for channel in range(3):
        offset = channel * 256
        for value, count in enumerate(histogram[offset : offset + 256]):
            total += value * count
    return total / (pixels * 3)
