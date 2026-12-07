"""macOS 커서, 클릭, 키 입력.

손쉬운 사용 권한이 있어야 다른 앱에 클릭과 글자가 전달된다.
"""

from __future__ import annotations

import atexit
import ctypes
import time

from Quartz import (
    CGEventCreate,
    CGEventCreateKeyboardEvent,
    CGEventCreateMouseEvent,
    CGEventGetLocation,
    CGEventKeyboardSetUnicodeString,
    CGEventPost,
    CGEventSetFlags,
    CGWarpMouseCursorPosition,
    kCGEventFlagMaskCommand,
    kCGEventLeftMouseDown,
    kCGEventLeftMouseUp,
    kCGHIDEventTap,
    kCGMouseButtonLeft,
)

KEY_RETURN = 36
KEY_DELETE = 51
KEY_A = 0

_access_checked = False


def _require_access() -> None:
    global _access_checked
    if _access_checked:
        return
    try:
        from ApplicationServices import AXIsProcessTrusted
    except Exception:
        _access_checked = True
        return
    if not AXIsProcessTrusted():
        raise OSError(
            "손쉬운 사용 권한이 없습니다. "
            "시스템 설정 > 개인정보 보호 및 보안 > 손쉬운 사용에서 "
            "터미널 또는 Python을 켜세요."
        )
    _access_checked = True


def get_cursor_pos() -> tuple[int, int]:
    event = CGEventCreate(None)
    if event is None:
        raise OSError("마우스 위치를 읽지 못했습니다.")
    point = CGEventGetLocation(event)
    return int(point.x), int(point.y)


def _post_mouse(kind: int, x: float, y: float) -> None:
    event = CGEventCreateMouseEvent(None, kind, (x, y), kCGMouseButtonLeft)
    if event is None:
        raise OSError("마우스 이벤트를 만들지 못했습니다.")
    CGEventPost(kCGHIDEventTap, event)


def release_left_button() -> None:
    try:
        x, y = get_cursor_pos()
    except OSError:
        x, y = 0, 0
    try:
        _post_mouse(kCGEventLeftMouseUp, float(x), float(y))
    except OSError:
        pass


def click_at(x: int, y: int) -> None:
    _require_access()
    point = (float(x), float(y))
    CGWarpMouseCursorPosition(point)
    time.sleep(0.03)
    try:
        _post_mouse(kCGEventLeftMouseDown, point[0], point[1])
        _post_mouse(kCGEventLeftMouseUp, point[0], point[1])
    finally:
        release_left_button()


def _post_key(keycode: int, command: bool) -> None:
    down = CGEventCreateKeyboardEvent(None, keycode, True)
    up = CGEventCreateKeyboardEvent(None, keycode, False)
    if down is None or up is None:
        raise OSError("키 이벤트를 만들지 못했습니다.")
    if command:
        CGEventSetFlags(down, kCGEventFlagMaskCommand)
        CGEventSetFlags(up, kCGEventFlagMaskCommand)
    CGEventPost(kCGHIDEventTap, down)
    CGEventPost(kCGHIDEventTap, up)


def _post_unicode(text: str) -> None:
    if not text:
        return
    encoded = text.encode("utf-16-le")
    count = len(encoded) // 2
    units = [encoded[index] | (encoded[index + 1] << 8) for index in range(0, len(encoded), 2)]
    buffer = (ctypes.c_uint16 * count)(*units)
    down = CGEventCreateKeyboardEvent(None, 0, True)
    up = CGEventCreateKeyboardEvent(None, 0, False)
    if down is None or up is None:
        raise OSError("글자 이벤트를 만들지 못했습니다.")
    CGEventKeyboardSetUnicodeString(down, count, buffer)
    CGEventKeyboardSetUnicodeString(up, count, buffer)
    CGEventPost(kCGHIDEventTap, down)
    CGEventPost(kCGHIDEventTap, up)


def tap_return() -> None:
    _post_key(KEY_RETURN, command=False)


def press_enter() -> None:
    _require_access()
    tap_return()


def clear_focused_text() -> None:
    _require_access()
    _post_key(KEY_A, command=True)
    time.sleep(0.05)
    _post_key(KEY_DELETE, command=False)


def type_text(text: str) -> None:
    _require_access()
    chunk: list[str] = []
    pending = 0
    for char in text:
        chunk.append(char)
        pending += 1
        if pending >= 20:
            _post_unicode("".join(chunk))
            chunk = []
            pending = 0
    if chunk:
        _post_unicode("".join(chunk))


atexit.register(release_left_button)
