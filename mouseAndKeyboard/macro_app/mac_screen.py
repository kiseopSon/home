"""macOS 화면 영역 캡처.

좌표는 클릭과 같은 쿼츠 좌표(주 모니터 왼쪽 위가 0, 0)를 쓴다.
레티나에서는 픽셀이 더 촘촘해도 요청한 가로·세로로 맞춘다.
"""

from __future__ import annotations

from PIL import Image
from Quartz import (
    CGDataProviderCopyData,
    CGImageGetBytesPerRow,
    CGImageGetDataProvider,
    CGImageGetHeight,
    CGImageGetWidth,
    CGRectMake,
    CGWindowListCreateImage,
    kCGNullWindowID,
    kCGWindowImageDefault,
    kCGWindowListOptionOnScreenOnly,
)


def grab_region(x: int, y: int, width: int, height: int) -> Image.Image:
    width = max(1, int(width))
    height = max(1, int(height))
    image = CGWindowListCreateImage(
        CGRectMake(float(x), float(y), float(width), float(height)),
        kCGWindowListOptionOnScreenOnly,
        kCGNullWindowID,
        kCGWindowImageDefault,
    )
    if image is None:
        raise OSError(
            "화면을 읽지 못했습니다. 시스템 설정 > 개인정보 보호 및 보안 > "
            "화면 기록에서 터미널 또는 Python을 허용하세요."
        )
    converted = _cgimage_to_pil(image)
    if converted.size != (width, height):
        converted = converted.resize((width, height), Image.Resampling.BOX)
    return converted


def _cgimage_to_pil(image: object) -> Image.Image:
    pixel_width = int(CGImageGetWidth(image))
    pixel_height = int(CGImageGetHeight(image))
    stride = int(CGImageGetBytesPerRow(image))
    if pixel_width < 1 or pixel_height < 1 or stride < pixel_width * 4:
        raise OSError("화면 이미지 형식을 읽지 못했습니다.")
    data = CGDataProviderCopyData(CGImageGetDataProvider(image))
    raw = bytes(data) if not isinstance(data, (bytes, bytearray)) else bytes(data)
    unpacked = Image.frombuffer(
        "RGBA",
        (pixel_width, pixel_height),
        raw,
        "raw",
        "BGRA",
        stride,
        1,
    )
    return unpacked.convert("RGB")
