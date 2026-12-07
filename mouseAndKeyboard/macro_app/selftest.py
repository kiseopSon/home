"""클릭과 키 입력 없이 예약 계산과 화면 비교를 확인한다."""

from __future__ import annotations

import sys
from datetime import datetime

from PIL import Image

from macro_app.config import MacroConfig, PointPreset
from macro_app.coords import screen_to_local
from macro_app.schedule import next_run
from macro_app.screen import mean_channel_diff


def check_schedule() -> None:
    cases = [
        (datetime(2026, 12, 7, 12, 0, 30), "minute", 1, datetime(2026, 12, 7, 12, 1, 0)),
        (datetime(2026, 12, 7, 12, 7, 0), "minute", 5, datetime(2026, 12, 7, 12, 10, 0)),
        (datetime(2026, 12, 7, 12, 10, 0), "minute", 5, datetime(2026, 12, 7, 12, 15, 0)),
        (datetime(2026, 12, 7, 23, 59, 1), "minute", 1, datetime(2026, 12, 8, 0, 0, 0)),
        (datetime(2026, 12, 7, 13, 20, 0), "hour", 1, datetime(2026, 12, 7, 14, 0, 0)),
        (datetime(2026, 12, 7, 14, 0, 0), "hour", 1, datetime(2026, 12, 7, 15, 0, 0)),
        (datetime(2026, 12, 7, 15, 10, 0), "hour", 2, datetime(2026, 12, 7, 16, 0, 0)),
        (datetime(2026, 12, 7, 23, 10, 0), "hour", 1, datetime(2026, 12, 8, 0, 0, 0)),
    ]
    for now, mode, every, expected in cases:
        actual = next_run(mode, every, now)
        if actual != expected:
            raise AssertionError(f"{now} {mode} every {every}: {actual} != {expected}")


def check_diff() -> None:
    black = Image.new("RGB", (4, 4), (0, 0, 0))
    shifted = Image.new("RGB", (4, 4), (30, 0, 0))
    same = mean_channel_diff(black, black)
    changed = mean_channel_diff(black, shifted)
    if same != 0:
        raise AssertionError(f"같은 화면 차이가 0이 아닙니다: {same}")
    if abs(changed - 10) > 0.01:
        raise AssertionError(f"채널 평균 차이가 10이 아닙니다: {changed}")


def check_config() -> None:
    config = MacroConfig(text="안녕", enter_mode="screen", schedule_every="5").normalized()
    if config.text != "안녕" or config.schedule_every != 5 or config.enter_mode != "screen":
        raise AssertionError("config normalize failed")
    try:
        MacroConfig(schedule_every="").normalized()
    except ValueError:
        return
    raise AssertionError("empty interval was accepted")


def check_presets() -> None:
    saved = MacroConfig.from_dict(
        {
            "click_x": 3,
            "click_y": 4,
            "presets": [
                {
                    "name": "채팅",
                    "click_x": 10,
                    "click_y": 20,
                    "watch_x": 1,
                    "watch_y": 2,
                    "watch_w": 30,
                    "watch_h": 40,
                }
            ],
        }
    )
    if saved.click_x != 3 or not saved.presets or saved.presets[0].name != "채팅":
        raise AssertionError("preset load failed")
    if saved.presets[0].click_x != 10 or saved.presets[0].watch_w != 30:
        raise AssertionError("preset coordinates changed")
    again = MacroConfig.from_dict(saved.to_dict())
    if again.presets[0].watch_h != 40 or again.presets[0].name != "채팅":
        raise AssertionError("preset roundtrip failed")
    legacy = MacroConfig.from_dict({"click_x": 8})
    if legacy.click_x != 8 or legacy.presets:
        raise AssertionError("config without presets should keep an empty list")
    if screen_to_local(-100, 40, -1920, 0) != (1820, 40):
        raise AssertionError("screen_to_local failed")
    if sys.platform == "win32":
        from macro_app.marker import virtual_screen

        origin_x, origin_y, width, height = virtual_screen()
        if width < 1 or height < 1:
            raise AssertionError("virtual screen is empty")
    try:
        PointPreset(name="  ", click_x=0, click_y=0).normalized()
    except ValueError:
        return
    raise AssertionError("blank preset name was accepted")


def check_input_layout() -> None:
    from macro_app.win_api import (
        KEYEVENTF_KEYUP,
        KEYEVENTF_UNICODE,
        MOUSEEVENTF_LEFTDOWN,
        VK_RETURN,
        _key_unicode,
        _key_vk,
        _mouse,
    )

    click = _mouse(MOUSEEVENTF_LEFTDOWN)
    if click.type != 0 or click.union.mi.dwFlags != MOUSEEVENTF_LEFTDOWN:
        raise AssertionError("mouse input layout mismatch")
    enter = _key_vk(VK_RETURN, True)
    if enter.union.ki.wVk != VK_RETURN or enter.union.ki.dwFlags != KEYEVENTF_KEYUP:
        raise AssertionError("key input layout mismatch")
    hangul = _key_unicode(ord("안"), False)
    if hangul.union.ki.wScan != ord("안") or hangul.union.ki.dwFlags != KEYEVENTF_UNICODE:
        raise AssertionError("unicode input layout mismatch")


def check_engine_flow() -> None:
    import macro_app.engine as engine

    calls: list[tuple] = []
    original = {
        "click_at": engine.click_at,
        "release_left_button": engine.release_left_button,
        "suspend_marks": engine.suspend_marks,
        "resume_marks": engine.resume_marks,
        "type_text": engine.type_text,
        "press_enter": engine.press_enter,
        "clear_focused_text": engine.clear_focused_text,
        "get_cursor_pos": engine.get_cursor_pos,
        "grab_region": engine.grab_region,
        "load_reference": engine.load_reference,
        "REFERENCE_PATH": engine.REFERENCE_PATH,
    }
    logs: list[str] = []
    try:
        engine.click_at = lambda x, y: calls.append(("click", x, y))
        engine.release_left_button = lambda: None
        engine.suspend_marks = lambda: False
        engine.resume_marks = lambda: None
        engine.type_text = lambda text: calls.append(("text", text))
        engine.press_enter = lambda: calls.append(("enter",))
        engine.clear_focused_text = lambda: calls.append(("clear",))
        engine.get_cursor_pos = lambda: (50, 50)
        reference = Image.new("RGB", (2, 2), (8, 8, 8))
        engine.load_reference = lambda path: reference
        engine.grab_region = lambda x, y, w, h: reference.copy()

        class Present:
            def exists(self) -> bool:
                return True

        engine.REFERENCE_PATH = Present()
        time_config = MacroConfig(
            click_x=11,
            click_y=22,
            text="안녕",
            enter_mode="time",
            focus_delay_ms=0,
        )
        runner = engine.MacroEngine(lambda: time_config, logs.append, lambda _message: None)
        runner._execute(time_config, runner._token_now())
        if calls != [("click", 11, 22), ("text", "안녕"), ("enter",)]:
            raise AssertionError(f"time mode calls: {calls}")

        calls.clear()
        screen_config = MacroConfig(
            click_x=3,
            click_y=4,
            text="화면",
            enter_mode="screen",
            focus_delay_ms=0,
            watch_timeout_sec=1,
            watch_tolerance=0,
        )
        runner._execute(screen_config, runner._token_now())
        if calls != [("click", 3, 4), ("text", "화면"), ("enter",)]:
            raise AssertionError(f"screen match calls: {calls}")

        calls.clear()
        engine.grab_region = lambda x, y, w, h: Image.new("RGB", (2, 2), (255, 0, 0))
        missed = MacroConfig(
            click_enabled=False,
            text="",
            enter_mode="screen",
            focus_delay_ms=0,
            watch_timeout_sec=1,
            watch_tolerance=0,
        )
        runner._execute(missed, runner._token_now())
        if calls:
            raise AssertionError(f"screen miss should not press enter: {calls}")
        if not any("엔터를 누르지 않았습니다" in line for line in logs):
            raise AssertionError(f"missing timeout log: {logs}")

        stale = runner._token_now()
        runner.stop()
        calls.clear()
        runner._execute(time_config, stale)
        if calls:
            raise AssertionError(f"stopped run should not type: {calls}")
        runner._execute(time_config, runner._token_now())
        if calls != [("click", 11, 22), ("text", "안녕"), ("enter",)]:
            raise AssertionError(f"run after stop: {calls}")
    finally:
        for name, value in original.items():
            setattr(engine, name, value)


def check_stay_awake() -> None:
    from macro_app.stay_awake import (
        ES_DISPLAY_REQUIRED,
        ES_SYSTEM_REQUIRED,
        SystemStayAwake,
        keep_awake_flags,
    )

    flags = keep_awake_flags()
    if not flags & ES_SYSTEM_REQUIRED:
        raise AssertionError("system stay-awake flag missing")
    if flags & ES_DISPLAY_REQUIRED:
        raise AssertionError("display must be allowed to turn off")
    keeper = SystemStayAwake()
    keeper.acquire()
    keeper.pulse(force=True)
    keeper.release()
    keeper.release()


def check_mac_awake_command() -> None:
    from macro_app.mac_awake import CAFFEINATE_COMMAND

    if "-d" in CAFFEINATE_COMMAND:
        raise AssertionError("caffeinate must not keep the display on")
    if "-i" not in CAFFEINATE_COMMAND:
        raise AssertionError("caffeinate must prevent idle sleep")


def check_windows() -> None:
    from macro_app.screen import grab_region
    from macro_app.win_api import get_cursor_pos, input_struct_size

    x, y = get_cursor_pos()
    if not isinstance(x, int) or not isinstance(y, int):
        raise AssertionError("마우스 좌표가 정수가 아닙니다.")
    size = input_struct_size()
    pointer = __import__("ctypes").sizeof(__import__("ctypes").c_void_p)
    expected = 40 if pointer == 8 else 28
    if size != expected:
        raise AssertionError(f"INPUT 크기가 {expected}이 아닙니다: {size}")
    image = grab_region(x, y, 2, 2)
    if image.size[0] < 1 or image.size[1] < 1:
        raise AssertionError("화면 일부를 읽지 못했습니다.")


def main() -> None:
    check_schedule()
    check_diff()
    check_config()
    check_presets()
    check_engine_flow()
    check_mac_awake_command()
    if sys.platform == "win32":
        check_input_layout()
        check_stay_awake()
        check_windows()
    print("selftest ok")


if __name__ == "__main__":
    main()
