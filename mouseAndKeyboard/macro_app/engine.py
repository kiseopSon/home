"""예약 루프와 클릭-입력-엔터 한 회차."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from datetime import datetime

from macro_app.config import MacroConfig
from macro_app.host import (
    SystemStayAwake,
    clear_focused_text,
    click_at,
    get_cursor_pos,
    press_enter,
    release_left_button,
    resume_marks,
    suspend_marks,
    type_text,
)
from macro_app.paths import REFERENCE_PATH
from macro_app.schedule import next_run
from macro_app.screen import grab_region, load_reference, mean_channel_diff

Log = Callable[[str], None]
ConfigSource = Callable[[], MacroConfig]


class MacroEngine:
    def __init__(self, get_config: ConfigSource, log: Log, on_status: Log) -> None:
        self._get_config = get_config
        self._log = log
        self._on_status = on_status
        self._guard = threading.Lock()
        self._busy = threading.Lock()
        self._token = 0
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._awake = SystemStayAwake()

    def is_running(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    def start(self) -> None:
        with self._guard:
            if self.is_running():
                return
            self._stop_event = threading.Event()
            stop_event = self._stop_event
            self._thread = threading.Thread(
                target=self._loop,
                args=(stop_event,),
                name="macro-schedule",
                daemon=True,
            )
            self._thread.start()

    def stop(self) -> None:
        release_left_button()
        with self._guard:
            self._token += 1
            self._stop_event.set()
        self._on_status("정지됨")

    def run_once(self) -> None:
        threading.Thread(target=self._run_once, name="macro-once", daemon=True).start()

    def test_click(self) -> None:
        threading.Thread(target=self._test_click, name="macro-click", daemon=True).start()

    def _run_once(self) -> None:
        self._execute(self._get_config(), self._token_now())

    def _test_click(self) -> None:
        config = self._get_config()
        if self._corner_blocks(config):
            self._log("마우스가 왼쪽 위 끝에 있어 클릭하지 않았습니다.")
            return
        try:
            self._click(config.click_x, config.click_y)
        except OSError as error:
            self._log(str(error))
            return
        self._log(f"시험 클릭 ({config.click_x}, {config.click_y})")

    def _loop(self, stop_event: threading.Event) -> None:
        self._log("예약을 시작했습니다.")
        self._on_status("예약 실행 중")
        try:
            self._awake.acquire()
            self._log("화면이 꺼져도 예약은 계속됩니다. 컴퓨터는 절전으로 들어가지 않습니다.")
        except OSError as error:
            self._log(f"절전 방지를 켜지 못했습니다. 화면이 꺼지면 예약이 멈출 수 있습니다. {error}")
        try:
            while not stop_event.is_set():
                self._awake.pulse()
                config = self._get_config()
                upcoming = next_run(config.schedule_mode, config.schedule_every, datetime.now())
                if not self._wait_until(upcoming, stop_event):
                    break
                if stop_event.is_set():
                    break
                self._execute(self._get_config(), self._token_now())
        except Exception as error:
            self._log(f"예약이 중단되었습니다. {error}")
        finally:
            self._awake.release()
            if stop_event.is_set():
                self._log("예약을 멈췄습니다.")
            self._on_status("정지됨")

    def _wait_until(self, when: datetime, stop_event: threading.Event) -> bool:
        shown = ""
        while not stop_event.is_set():
            self._awake.pulse()
            remaining = (when - datetime.now()).total_seconds()
            if remaining <= 0:
                return True
            label = f"다음 실행 {when.strftime('%H:%M:%S')}  ({int(remaining)}초 후)"
            if label != shown:
                self._on_status(label)
                shown = label
            stop_event.wait(0.1)
        return False

    def _execute(self, config: MacroConfig, token: int) -> None:
        if not self._busy.acquire(blocking=False):
            self._log("이전 동작이 아직 끝나지 않아 이번 회차를 건너뜁니다.")
            return
        try:
            self._execute_locked(config, token)
        except Exception as error:
            self._log(f"오류: {error}")
        finally:
            self._busy.release()

    def _execute_locked(self, config: MacroConfig, token: int) -> None:
        if self._cancelled(token):
            return
        if self._corner_blocks(config):
            self._log("마우스가 왼쪽 위 끝에 있어 이번 회차를 멈췄습니다.")
            self.stop()
            return

        if config.click_enabled:
            self._click(config.click_x, config.click_y)
            self._log(f"클릭 ({config.click_x}, {config.click_y})")
            if not self._sleep(config.focus_delay_ms / 1000, token):
                self._log("입력을 기다리다 멈췄습니다.")
                return
        else:
            self._log("클릭을 건너뛰고 현재 포커스에 입력합니다.")

        if self._cancelled(token) or self._corner_blocks(config):
            self._log("글자를 넣기 전에 멈췄습니다.")
            if self._corner_blocks(config):
                self.stop()
            return

        if config.clear_before_type:
            clear_focused_text()
            self._log("입력 칸을 비웠습니다.")
            if not self._sleep(0.05, token):
                return

        if config.text:
            type_text(config.text)
            self._log("텍스트를 입력했습니다.")
        else:
            self._log("입력할 텍스트가 없어 글자 입력은 건너뜁니다.")

        if self._cancelled(token):
            self._log("엔터 전에 멈췄습니다.")
            return

        if config.enter_mode == "time":
            press_enter()
            self._log("시간이 되어 엔터를 눌렀습니다.")
            return

        self._wait_for_screen(config, token)

    def _wait_for_screen(self, config: MacroConfig, token: int) -> None:
        if not REFERENCE_PATH.exists():
            self._log("기준 화면이 없어 엔터를 누르지 않았습니다.")
            return
        try:
            reference = load_reference(REFERENCE_PATH)
        except OSError as error:
            self._log(f"기준 화면을 열지 못해 엔터를 누르지 않았습니다. {error}")
            return

        deadline = time.monotonic() + config.watch_timeout_sec
        self._log("화면이 기준과 같아지기를 기다립니다.")
        self._on_status("화면을 확인하는 중")
        while time.monotonic() < deadline:
            if self._cancelled(token):
                self._log("화면을 기다리다 멈췄습니다.")
                return
            if self._corner_blocks(config):
                self._log("마우스가 왼쪽 위 끝에 있어 화면 대기를 멈췄습니다.")
                self.stop()
                return
            try:
                current = grab_region(config.watch_x, config.watch_y, config.watch_w, config.watch_h)
                difference = mean_channel_diff(current, reference)
            except ValueError as error:
                self._log(f"{error} 기준 화면을 다시 캡처해야 엔터를 누릅니다.")
                return
            except OSError as error:
                self._log(f"화면을 읽지 못했습니다. {error}")
                return
            if difference <= config.watch_tolerance:
                if self._cancelled(token):
                    self._log("엔터 전에 멈췄습니다.")
                    return
                press_enter()
                self._log(f"화면이 일치했습니다 (차이 {difference:.1f}). 엔터를 눌렀습니다.")
                return
            if not self._sleep(0.2, token):
                self._log("화면을 기다리다 멈췄습니다.")
                return
        self._log("제한 시간 안에 기준 화면이 나오지 않아 엔터를 누르지 않았습니다.")

    def _click(self, x: int, y: int) -> None:
        suspended = suspend_marks()
        try:
            if suspended:
                time.sleep(0.06)
            click_at(x, y)
        finally:
            release_left_button()
            if suspended:
                resume_marks()

    def _sleep(self, seconds: float, token: int) -> bool:
        end = time.monotonic() + max(0.0, seconds)
        while time.monotonic() < end:
            if self._cancelled(token):
                return False
            time.sleep(min(0.05, end - time.monotonic()))
        return not self._cancelled(token)

    def _cancelled(self, token: int) -> bool:
        return token != self._token_now()

    def _token_now(self) -> int:
        with self._guard:
            return self._token

    def _corner_blocks(self, config: MacroConfig) -> bool:
        if config.click_enabled and config.click_x <= 2 and config.click_y <= 2:
            return False
        x, y = get_cursor_pos()
        return x <= 2 and y <= 2
