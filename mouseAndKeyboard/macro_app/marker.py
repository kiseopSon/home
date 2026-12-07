"""클릭 점과 감시 영역을 화면에 그린다.

이 창은 입력을 받지 않는다. 히트 테스트는 통과하고, Tk 창이 아니라서
마우스 버튼을 붙잡지 않는다. 클릭 직전에는 잠깐 숨긴다.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from macro_app.coords import screen_to_local

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_POPUP = 0x80000000
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
LWA_COLORKEY = 0x00000001
COLOR_KEY = 0x00010101
WM_DESTROY = 0x0002
WM_PAINT = 0x000F
WM_NCHITTEST = 0x0084
WM_MOUSEACTIVATE = 0x0021
HTTRANSPARENT = -1
MA_NOACTIVATE = 3
PS_SOLID = 0
NULL_BRUSH = 5
TRANSPARENT_BK = 1
GWL_EXSTYLE = -20

CLICK_COLOR = 0x00303BFF
WATCH_COLOR = 0x00FF7D2D
LABEL_FILL = 0x00111111
LABEL_TEXT = 0x00FFFFFF

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", wintypes.HDC),
        ("fErase", wintypes.BOOL),
        ("rcPaint", wintypes.RECT),
        ("fRestore", wintypes.BOOL),
        ("fIncUpdate", wintypes.BOOL),
        ("rgbReserved", wintypes.BYTE * 32),
    ]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
user32.GetSystemMetrics.restype = ctypes.c_int
user32.RegisterClassW.argtypes = (ctypes.POINTER(WNDCLASSW),)
user32.RegisterClassW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = (
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    wintypes.HMENU,
    wintypes.HINSTANCE,
    wintypes.LPVOID,
)
user32.CreateWindowExW.restype = wintypes.HWND
user32.DefWindowProcW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user32.DefWindowProcW.restype = LRESULT
user32.DestroyWindow.argtypes = (wintypes.HWND,)
user32.DestroyWindow.restype = wintypes.BOOL
user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
user32.ShowWindow.restype = wintypes.BOOL
user32.SetLayeredWindowAttributes.argtypes = (wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD)
user32.SetLayeredWindowAttributes.restype = wintypes.BOOL
user32.BeginPaint.argtypes = (wintypes.HWND, ctypes.POINTER(PAINTSTRUCT))
user32.BeginPaint.restype = wintypes.HDC
user32.EndPaint.argtypes = (wintypes.HWND, ctypes.POINTER(PAINTSTRUCT))
user32.EndPaint.restype = wintypes.BOOL
user32.FillRect.argtypes = (wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.HBRUSH)
user32.FillRect.restype = ctypes.c_int
user32.InvalidateRect.argtypes = (wintypes.HWND, ctypes.c_void_p, wintypes.BOOL)
user32.InvalidateRect.restype = wintypes.BOOL
user32.UpdateWindow.argtypes = (wintypes.HWND,)
user32.UpdateWindow.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = (
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
)
user32.SetWindowPos.restype = wintypes.BOOL
kernel32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE
gdi32.CreateSolidBrush.argtypes = (wintypes.COLORREF,)
gdi32.CreateSolidBrush.restype = wintypes.HBRUSH
gdi32.CreatePen.argtypes = (ctypes.c_int, ctypes.c_int, wintypes.COLORREF)
gdi32.CreatePen.restype = wintypes.HPEN
gdi32.CreateFontW.argtypes = (
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPCWSTR,
)
gdi32.CreateFontW.restype = wintypes.HFONT
gdi32.SelectObject.argtypes = (wintypes.HDC, wintypes.HGDIOBJ)
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = (wintypes.HGDIOBJ,)
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.GetStockObject.argtypes = (ctypes.c_int,)
gdi32.GetStockObject.restype = wintypes.HGDIOBJ
gdi32.SetBkMode.argtypes = (wintypes.HDC, ctypes.c_int)
gdi32.SetBkMode.restype = ctypes.c_int
gdi32.SetTextColor.argtypes = (wintypes.HDC, wintypes.COLORREF)
gdi32.SetTextColor.restype = wintypes.COLORREF
gdi32.TextOutW.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.LPCWSTR, ctypes.c_int)
gdi32.TextOutW.restype = wintypes.BOOL
gdi32.GetTextExtentPoint32W.argtypes = (wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(SIZE))
gdi32.GetTextExtentPoint32W.restype = wintypes.BOOL
gdi32.Ellipse.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int)
gdi32.Ellipse.restype = wintypes.BOOL
gdi32.Rectangle.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int)
gdi32.Rectangle.restype = wintypes.BOOL
gdi32.MoveToEx.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)
gdi32.MoveToEx.restype = wintypes.BOOL
gdi32.LineTo.argtypes = (wintypes.HDC, ctypes.c_int, ctypes.c_int)
gdi32.LineTo.restype = wintypes.BOOL

if ctypes.sizeof(ctypes.c_void_p) == 8:
    _get_long = user32.GetWindowLongPtrW
    _long = ctypes.c_longlong
else:
    _get_long = user32.GetWindowLongW
    _long = ctypes.c_long
_get_long.argtypes = (wintypes.HWND, ctypes.c_int)
_get_long.restype = _long

_windows: dict[int, "ScreenMarks"] = {}
_class_ready = False
_proc_ref = None
_current: "ScreenMarks | None" = None


def virtual_screen() -> tuple[int, int, int, int]:
    return (
        user32.GetSystemMetrics(SM_XVIRTUALSCREEN),
        user32.GetSystemMetrics(SM_YVIRTUALSCREEN),
        user32.GetSystemMetrics(SM_CXVIRTUALSCREEN),
        user32.GetSystemMetrics(SM_CYVIRTUALSCREEN),
    )


def suspend_marks() -> bool:
    """클릭 직전에 표시를 숨긴다. 숨겼으면 True."""
    marks = _current
    if marks is None or not marks.visible:
        return False
    marks.hide(temporary=True)
    return True


def resume_marks() -> None:
    marks = _current
    if marks is None or not marks.resume_after_click:
        return
    marks.resume_after_click = False
    marks.reveal()


def _hwnd_key(hwnd: int) -> int:
    return int(hwnd)


def _wnd_proc(hwnd: int, msg: int, wparam: int, lparam: int) -> int:
    if msg == WM_NCHITTEST:
        return HTTRANSPARENT
    if msg == WM_MOUSEACTIVATE:
        return MA_NOACTIVATE
    if msg == WM_PAINT:
        marks = _windows.get(_hwnd_key(hwnd))
        if marks is not None:
            marks.paint(hwnd)
            return 0
    if msg == WM_DESTROY:
        _windows.pop(_hwnd_key(hwnd), None)
        return 0
    return int(user32.DefWindowProcW(hwnd, msg, wparam, lparam))


def _ensure_class() -> None:
    global _class_ready, _proc_ref
    if _class_ready:
        return
    _proc_ref = WNDPROC(_wnd_proc)
    window_class = WNDCLASSW()
    window_class.lpfnWndProc = _proc_ref
    window_class.hInstance = kernel32.GetModuleHandleW(None)
    window_class.hbrBackground = gdi32.CreateSolidBrush(COLOR_KEY)
    window_class.lpszClassName = "MouseMacroMarkOverlay"
    atom = user32.RegisterClassW(ctypes.byref(window_class))
    if not atom and ctypes.get_last_error() not in (0, 1410):
        raise OSError("좌표 표시 창을 등록하지 못했습니다.")
    _class_ready = True


class ScreenMarks:
    def __init__(self, _root: object = None) -> None:
        global _current
        self.hwnd: wintypes.HWND | None = None
        self.visible = False
        self.resume_after_click = False
        self.click: tuple[int, int] | None = None
        self.watch: tuple[int, int, int, int] | None = None
        self.origin = (0, 0, 0, 0)
        _current = self

    def show(
        self,
        click: tuple[int, int] | None,
        watch: tuple[int, int, int, int] | None,
    ) -> None:
        origin_x, origin_y, width, height = virtual_screen()
        if width <= 0 or height <= 0:
            raise OSError("화면 크기를 읽지 못했습니다.")
        self.click = click
        self.watch = watch
        self.origin = (origin_x, origin_y, width, height)
        self._ensure_window()
        assert self.hwnd is not None
        user32.SetWindowPos(
            self.hwnd,
            wintypes.HWND(HWND_TOPMOST),
            origin_x,
            origin_y,
            width,
            height,
            SWP_NOACTIVATE | SWP_SHOWWINDOW,
        )
        user32.InvalidateRect(self.hwnd, None, True)
        user32.UpdateWindow(self.hwnd)
        self.visible = True
        self.resume_after_click = False

    def hide(self, temporary: bool = False) -> None:
        self.resume_after_click = bool(temporary and self.visible)
        if self.hwnd is not None:
            user32.ShowWindow(self.hwnd, SW_HIDE)
        self.visible = False

    def reveal(self) -> None:
        if self.hwnd is None:
            return
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        self.visible = True

    def destroy(self) -> None:
        hwnd = self.hwnd
        self.hwnd = None
        self.visible = False
        self.resume_after_click = False
        if hwnd is not None:
            _windows.pop(_hwnd_key(hwnd), None)
            user32.DestroyWindow(hwnd)

    def exstyle(self) -> int:
        if self.hwnd is None:
            return 0
        return int(_get_long(self.hwnd, GWL_EXSTYLE))

    def paint(self, hwnd: int) -> None:
        paint = PAINTSTRUCT()
        hdc = user32.BeginPaint(hwnd, ctypes.byref(paint))
        if not hdc:
            return
        try:
            self._draw(hdc)
        finally:
            user32.EndPaint(hwnd, ctypes.byref(paint))

    def _ensure_window(self) -> None:
        if self.hwnd is not None:
            return
        _ensure_class()
        origin_x, origin_y, width, height = self.origin
        hwnd = user32.CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            "MouseMacroMarkOverlay",
            "",
            WS_POPUP,
            origin_x,
            origin_y,
            width,
            height,
            None,
            None,
            kernel32.GetModuleHandleW(None),
            None,
        )
        if not hwnd:
            raise OSError("좌표 표시 창을 만들지 못했습니다.")
        if not user32.SetLayeredWindowAttributes(hwnd, COLOR_KEY, 0, LWA_COLORKEY):
            user32.DestroyWindow(hwnd)
            raise OSError("좌표 표시를 클릭 통과 상태로 만들지 못했습니다.")
        self.hwnd = hwnd
        _windows[_hwnd_key(hwnd)] = self

    def _draw(self, hdc: wintypes.HDC) -> None:
        origin_x, origin_y, width, height = self.origin
        background = gdi32.CreateSolidBrush(COLOR_KEY)
        rect = wintypes.RECT(0, 0, width, height)
        user32.FillRect(hdc, ctypes.byref(rect), background)
        gdi32.DeleteObject(background)
        if self.click is not None:
            x, y = screen_to_local(self.click[0], self.click[1], origin_x, origin_y)
            self._draw_click(hdc, x, y, f"클릭 {self.click[0]}, {self.click[1]}")
        if self.watch is not None:
            left, top = screen_to_local(self.watch[0], self.watch[1], origin_x, origin_y)
            label = f"감시 {self.watch[0]}, {self.watch[1]}  {self.watch[2]}×{self.watch[3]}"
            self._draw_rect(hdc, left, top, int(self.watch[2]), int(self.watch[3]))
            self._draw_label(hdc, left, top - 24, label, WATCH_COLOR, width)

    def _draw_click(self, hdc: wintypes.HDC, x: int, y: int, label: str) -> None:
        self._stroke_ellipse(hdc, x, y, 16, CLICK_COLOR, 3)
        self._line(hdc, x - 28, y, x + 28, y, CLICK_COLOR, 2)
        self._line(hdc, x, y - 28, x, y + 28, CLICK_COLOR, 2)
        self._fill_ellipse(hdc, x, y, 2, CLICK_COLOR)
        _, _, width, _height = self.origin
        self._draw_label(hdc, x + 22, y - 28, label, CLICK_COLOR, width)

    def _draw_rect(self, hdc: wintypes.HDC, x: int, y: int, width: int, height: int) -> None:
        pen = gdi32.CreatePen(PS_SOLID, 3, WATCH_COLOR)
        old_pen = gdi32.SelectObject(hdc, pen)
        old_brush = gdi32.SelectObject(hdc, gdi32.GetStockObject(NULL_BRUSH))
        gdi32.Rectangle(hdc, x, y, x + width, y + height)
        gdi32.SelectObject(hdc, old_brush)
        gdi32.SelectObject(hdc, old_pen)
        gdi32.DeleteObject(pen)

    def _stroke_ellipse(
        self, hdc: wintypes.HDC, x: int, y: int, radius: int, color: int, thickness: int
    ) -> None:
        pen = gdi32.CreatePen(PS_SOLID, thickness, color)
        old_pen = gdi32.SelectObject(hdc, pen)
        old_brush = gdi32.SelectObject(hdc, gdi32.GetStockObject(NULL_BRUSH))
        gdi32.Ellipse(hdc, x - radius, y - radius, x + radius, y + radius)
        gdi32.SelectObject(hdc, old_brush)
        gdi32.SelectObject(hdc, old_pen)
        gdi32.DeleteObject(pen)

    def _fill_ellipse(self, hdc: wintypes.HDC, x: int, y: int, radius: int, color: int) -> None:
        brush = gdi32.CreateSolidBrush(color)
        old_brush = gdi32.SelectObject(hdc, brush)
        old_pen = gdi32.SelectObject(hdc, gdi32.GetStockObject(8))
        gdi32.Ellipse(hdc, x - radius, y - radius, x + radius, y + radius)
        gdi32.SelectObject(hdc, old_pen)
        gdi32.SelectObject(hdc, old_brush)
        gdi32.DeleteObject(brush)

    def _line(
        self, hdc: wintypes.HDC, x1: int, y1: int, x2: int, y2: int, color: int, thickness: int
    ) -> None:
        pen = gdi32.CreatePen(PS_SOLID, thickness, color)
        old_pen = gdi32.SelectObject(hdc, pen)
        gdi32.MoveToEx(hdc, x1, y1, None)
        gdi32.LineTo(hdc, x2, y2)
        gdi32.SelectObject(hdc, old_pen)
        gdi32.DeleteObject(pen)

    def _draw_label(
        self, hdc: wintypes.HDC, x: int, y: int, text: str, color: int, canvas_width: int
    ) -> None:
        font = gdi32.CreateFontW(-15, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 0, 0, "Malgun Gothic")
        old_font = gdi32.SelectObject(hdc, font)
        size = SIZE()
        gdi32.GetTextExtentPoint32W(hdc, text, len(text), ctypes.byref(size))
        box_width = int(size.cx) + 12
        box_height = max(20, int(size.cy) + 6)
        if x + box_width > canvas_width:
            x = max(0, x - box_width - 44)
        if y < 0:
            y += 52
        fill = gdi32.CreateSolidBrush(LABEL_FILL)
        border = gdi32.CreatePen(PS_SOLID, 1, color)
        old_pen = gdi32.SelectObject(hdc, border)
        old_brush = gdi32.SelectObject(hdc, fill)
        gdi32.Rectangle(hdc, x, y, x + box_width, y + box_height)
        gdi32.SelectObject(hdc, old_brush)
        gdi32.SelectObject(hdc, old_pen)
        gdi32.DeleteObject(fill)
        gdi32.DeleteObject(border)
        gdi32.SetBkMode(hdc, TRANSPARENT_BK)
        gdi32.SetTextColor(hdc, LABEL_TEXT)
        gdi32.TextOutW(hdc, x + 6, y + 3, text, len(text))
        gdi32.SelectObject(hdc, old_font)
        gdi32.DeleteObject(font)
