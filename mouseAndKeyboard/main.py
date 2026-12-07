"""마우스·키보드 매크로 실행 입구."""

from __future__ import annotations

import sys
import traceback
from pathlib import Path


def enable_dpi() -> None:
    """윈도우에서 배율이 100%가 아니어도 저장한 픽셀 좌표를 그대로 쓰게 한다."""
    if sys.platform != "win32":
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _report_startup_error(log_path: Path) -> None:
    message = f"실행 오류가 발생했습니다.\n{log_path}"
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "마우스·키보드 매크로", 0x10)
        return
    sys.stderr.write(message + "\n")


def main() -> None:
    if sys.platform not in ("win32", "darwin"):
        raise RuntimeError("Windows와 macOS만 지원합니다.")
    enable_dpi()
    from macro_app.ui import run

    run()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_path = Path(__file__).resolve().parent / "error.log"
        log_path.write_text(traceback.format_exc(), encoding="utf-8")
        _report_startup_error(log_path)
        raise
