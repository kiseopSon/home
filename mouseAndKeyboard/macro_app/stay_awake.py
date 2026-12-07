"""예약이 돌아가는 동안 컴퓨터는 켜 두고, 화면은 꺼질 수 있게 한다."""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

POWER_REQUEST_CONTEXT_VERSION = 0
POWER_REQUEST_CONTEXT_SIMPLE_STRING = 0x00000001
POWER_REQUEST_EXECUTION_REQUIRED = 3

# 화면 켜 두기 플래그는 넣지 않는다. 시스템 절전만 막는다.
KEEP_AWAKE_FLAGS = ES_CONTINUOUS | ES_SYSTEM_REQUIRED


class _Detail(ctypes.Structure):
    _fields_ = [
        ("LocalizedReasonModule", wintypes.HMODULE),
        ("LocalizedReasonId", wintypes.ULONG),
        ("ReasonStringCount", wintypes.ULONG),
        ("ReasonStrings", ctypes.c_void_p),
    ]


class _Reason(ctypes.Union):
    _fields_ = [
        ("Detailed", _Detail),
        ("SimpleReasonString", wintypes.LPCWSTR),
    ]


class _ReasonContext(ctypes.Structure):
    _fields_ = [
        ("Version", wintypes.ULONG),
        ("Flags", wintypes.DWORD),
        ("Reason", _Reason),
    ]


kernel32.SetThreadExecutionState.argtypes = (wintypes.DWORD,)
kernel32.SetThreadExecutionState.restype = wintypes.DWORD
kernel32.PowerCreateRequest.argtypes = (ctypes.POINTER(_ReasonContext),)
kernel32.PowerCreateRequest.restype = wintypes.HANDLE
kernel32.PowerSetRequest.argtypes = (wintypes.HANDLE, ctypes.c_int)
kernel32.PowerSetRequest.restype = wintypes.BOOL
kernel32.PowerClearRequest.argtypes = (wintypes.HANDLE, ctypes.c_int)
kernel32.PowerClearRequest.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
kernel32.CloseHandle.restype = wintypes.BOOL


def keep_awake_flags() -> int:
    return KEEP_AWAKE_FLAGS


class SystemStayAwake:
    def __init__(self) -> None:
        self._request: wintypes.HANDLE | None = None
        self._context: _ReasonContext | None = None
        self._reason_buffer = ctypes.create_unicode_buffer("마우스·키보드 매크로가 예약 실행 중입니다.")
        self._active = False
        self._execution_set = False
        self._last_pulse = 0.0

    def acquire(self) -> None:
        if self._active:
            self.pulse(force=True)
            return
        previous = kernel32.SetThreadExecutionState(KEEP_AWAKE_FLAGS)
        self._execution_set = previous != 0
        self._open_power_request()
        self._active = self._execution_set or self._request is not None
        self._last_pulse = time.monotonic()
        if not self._active:
            raise OSError("절전 방지를 켜지 못했습니다.")

    def pulse(self, force: bool = False) -> None:
        if not self._active:
            return
        now = time.monotonic()
        if not force and now - self._last_pulse < 30:
            return
        kernel32.SetThreadExecutionState(KEEP_AWAKE_FLAGS)
        self._last_pulse = now

    def release(self) -> None:
        request = self._request
        self._request = None
        self._context = None
        if request:
            kernel32.PowerClearRequest(request, POWER_REQUEST_EXECUTION_REQUIRED)
            kernel32.CloseHandle(request)
        if self._execution_set:
            kernel32.SetThreadExecutionState(ES_CONTINUOUS)
        self._execution_set = False
        self._active = False

    def _open_power_request(self) -> None:
        context = _ReasonContext()
        context.Version = POWER_REQUEST_CONTEXT_VERSION
        context.Flags = POWER_REQUEST_CONTEXT_SIMPLE_STRING
        context.Reason.SimpleReasonString = ctypes.cast(self._reason_buffer, wintypes.LPCWSTR)
        handle = kernel32.PowerCreateRequest(ctypes.byref(context))
        if not handle:
            return
        if not kernel32.PowerSetRequest(handle, POWER_REQUEST_EXECUTION_REQUIRED):
            kernel32.CloseHandle(handle)
            return
        self._context = context
        self._request = handle
