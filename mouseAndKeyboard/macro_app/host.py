"""지금 운영체제에 맞는 입력, 표시, 절전 방지."""

from __future__ import annotations

import sys

if sys.platform == "win32":
    from macro_app.marker import ScreenMarks, resume_marks, suspend_marks
    from macro_app.stay_awake import SystemStayAwake
    from macro_app.win_api import (
        clear_focused_text,
        click_at,
        get_cursor_pos,
        press_enter,
        release_left_button,
        type_text,
    )
elif sys.platform == "darwin":
    from macro_app.mac_awake import SystemStayAwake
    from macro_app.mac_input import (
        clear_focused_text,
        click_at,
        get_cursor_pos,
        press_enter,
        release_left_button,
        type_text,
    )
    from macro_app.mac_marker import MacMarks as ScreenMarks
    from macro_app.mac_marker import resume_marks, suspend_marks
else:
    raise RuntimeError("Windows와 macOS만 지원합니다.")

__all__ = [
    "ScreenMarks",
    "SystemStayAwake",
    "clear_focused_text",
    "click_at",
    "get_cursor_pos",
    "press_enter",
    "release_left_button",
    "resume_marks",
    "suspend_marks",
    "type_text",
]
