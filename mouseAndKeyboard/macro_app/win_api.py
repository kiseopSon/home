"""윈도우 커서, 클릭, 키 입력."""

from __future__ import annotations

import atexit
import ctypes
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK_RETURN = 0x0D
VK_CONTROL = 0x11
VK_A = 0x41
VK_DELETE = 0x2E

ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class INPUTUNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    # 64비트에서는 DWORD 뒤에 4바이트가 붙어 INPUT 크기가 40이 된다.
    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", INPUTUNION),
    ]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
user32.SetCursorPos.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
user32.GetCursorPos.restype = wintypes.BOOL


def input_struct_size() -> int:
    return ctypes.sizeof(INPUT)


def get_cursor_pos() -> tuple[int, int]:
    point = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        raise OSError("마우스 위치를 읽지 못했습니다.")
    return int(point.x), int(point.y)


def _send(inputs: list[INPUT]) -> None:
    if not inputs:
        return
    array = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), array, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        error = ctypes.get_last_error()
        raise OSError(f"입력 전송에 실패했습니다. ({sent}/{len(inputs)}, 오류 {error})")


def _mouse(flags: int) -> INPUT:
    return INPUT(type=INPUT_MOUSE, union=INPUTUNION(mi=MOUSEINPUT(0, 0, 0, flags, 0, 0)))


def _key_vk(vk: int, key_up: bool) -> INPUT:
    flags = KEYEVENTF_KEYUP if key_up else 0
    return INPUT(type=INPUT_KEYBOARD, union=INPUTUNION(ki=KEYBDINPUT(vk, 0, flags, 0, 0)))


def _key_unicode(code: int, key_up: bool) -> INPUT:
    flags = KEYEVENTF_UNICODE
    if key_up:
        flags |= KEYEVENTF_KEYUP
    return INPUT(type=INPUT_KEYBOARD, union=INPUTUNION(ki=KEYBDINPUT(0, code, flags, 0, 0)))


def release_left_button() -> None:
    """왼쪽 버튼이 눌린 채로 남지 않게 뗀다."""
    try:
        _send([_mouse(MOUSEEVENTF_LEFTUP)])
    except OSError:
        pass


def click_at(x: int, y: int) -> None:
    if not user32.SetCursorPos(int(x), int(y)):
        raise OSError("마우스를 지정한 좌표로 옮기지 못했습니다.")
    time.sleep(0.03)
    try:
        _send([_mouse(MOUSEEVENTF_LEFTDOWN), _mouse(MOUSEEVENTF_LEFTUP)])
    finally:
        release_left_button()


atexit.register(release_left_button)


def tap_vk(vk: int) -> None:
    _send([_key_vk(vk, False), _key_vk(vk, True)])


def ctrl_combo(vk: int) -> None:
    _send(
        [
            _key_vk(VK_CONTROL, False),
            _key_vk(vk, False),
            _key_vk(vk, True),
            _key_vk(VK_CONTROL, True),
        ]
    )


def clear_focused_text() -> None:
    ctrl_combo(VK_A)
    time.sleep(0.05)
    tap_vk(VK_DELETE)


def press_enter() -> None:
    tap_vk(VK_RETURN)


def type_text(text: str) -> None:
    """클립보드를 바꾸지 않고 유니코드 글자를 넣는다."""
    pending: list[INPUT] = []
    for char in text:
        code = ord(char)
        if code > 0xFFFF:
            code -= 0x10000
            units = (0xD800 + (code >> 10), 0xDC00 + (code & 0x3FF))
        else:
            units = (code,)
        for unit in units:
            pending.append(_key_unicode(unit, False))
            pending.append(_key_unicode(unit, True))
        if len(pending) >= 40:
            _send(pending)
            pending = []
    if pending:
        _send(pending)
