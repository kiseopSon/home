"""매크로 설정 창."""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

from macro_app.config import MacroConfig, PointPreset, load_config, save_config
from macro_app.engine import MacroEngine
from macro_app.host import ScreenMarks, get_cursor_pos
from macro_app.paths import CONFIG_PATH, REFERENCE_PATH
from macro_app.screen import grab_region, load_reference, mean_channel_diff, save_reference

UI_FONT = "Apple SD Gothic Neo" if sys.platform == "darwin" else "Malgun Gothic"

HOTKEY_GAP_SEC = 0.4


class MacroApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("마우스·키보드 매크로")
        self.root.minsize(640, 700)
        self.root.geometry("700x780")
        self.events: queue.Queue[tuple[str, str]] = queue.Queue()
        self._config_lock = threading.Lock()
        self._config = MacroConfig()
        self._last_hotkey = 0.0
        self.listener = None

        self.schedule_mode = tk.StringVar(value="minute")
        self.schedule_every = tk.StringVar(value="1")
        self.click_enabled = tk.BooleanVar(value=True)
        self.click_x = tk.StringVar(value="0")
        self.click_y = tk.StringVar(value="0")
        self.focus_delay_ms = tk.StringVar(value="250")
        self.clear_before_type = tk.BooleanVar(value=False)
        self.enter_mode = tk.StringVar(value="time")
        self.watch_x = tk.StringVar(value="0")
        self.watch_y = tk.StringVar(value="0")
        self.watch_w = tk.StringVar(value="120")
        self.watch_h = tk.StringVar(value="40")
        self.watch_timeout_sec = tk.StringVar(value="30")
        self.watch_tolerance = tk.StringVar(value="20")
        self.cursor_var = tk.StringVar(value="현재 마우스  …")
        self.status_var = tk.StringVar(value="정지됨")
        self.preset_name = tk.StringVar(value="")
        self._presets: list[PointPreset] = []
        self._show_watch_mark = False

        self._build()
        self.marks = ScreenMarks(self.root)
        self._load()
        self.engine = MacroEngine(self.snapshot, self._emit_log, self._emit_status)
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.root.bind("<Escape>", lambda _event: self._emergency_stop())
        self._last_emergency = 0.0
        self._install_hotkeys()
        self._poll()
        self._track_cursor()
        self._log_line("준비됨. F6 클릭 위치, F7 감시 위치, F8 시작/정지, F9 또는 ESC 정지.")
        if self._config.click_x or self._config.click_y or self._show_watch_mark:
            self._show_marks(include_watch=self._show_watch_mark)

    def _build(self) -> None:
        style = ttk.Style(self.root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        self.root.option_add("*Font", (UI_FONT, 10))

        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(0, weight=1)

        scroll_host = ttk.Frame(outer)
        scroll_host.grid(row=0, column=0, sticky="nsew")
        scroll_host.columnconfigure(0, weight=1)
        scroll_host.rowconfigure(0, weight=1)
        canvas = tk.Canvas(
            scroll_host,
            highlightthickness=0,
            background=style.lookup("TFrame", "background") or "#f0f0f0",
        )
        scrollbar = ttk.Scrollbar(scroll_host, orient="vertical", command=canvas.yview)
        settings = ttk.Frame(canvas)
        settings.columnconfigure(0, weight=1)
        settings_id = canvas.create_window((0, 0), window=settings, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        def fit_settings(event: tk.Event) -> None:
            canvas.itemconfigure(settings_id, width=event.width)

        def remember_scroll(_event: tk.Event) -> None:
            canvas.configure(scrollregion=canvas.bbox("all"))

        canvas.bind("<Configure>", fit_settings)
        settings.bind("<Configure>", remember_scroll)

        def on_mousewheel(event: tk.Event) -> None:
            widget = self.root.winfo_containing(self.root.winfo_pointerx(), self.root.winfo_pointery())
            while widget is not None:
                if isinstance(widget, tk.Text):
                    return
                if widget in (canvas, settings):
                    canvas.yview_scroll(int(-event.delta / 120), "units")
                    return
                widget = getattr(widget, "master", None)

        self.root.bind_all("<MouseWheel>", on_mousewheel)

        schedule = ttk.LabelFrame(settings, text="예약", padding=10)
        schedule.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Radiobutton(
            schedule, text="매 N분", value="minute", variable=self.schedule_mode
        ).grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(
            schedule, text="매 N시간", value="hour", variable=self.schedule_mode
        ).grid(row=0, column=1, sticky="w", padx=(12, 0))
        ttk.Label(schedule, text="간격").grid(row=0, column=2, padx=(16, 4))
        ttk.Spinbox(schedule, from_=1, to=60, width=6, textvariable=self.schedule_every).grid(
            row=0, column=3, sticky="w"
        )
        ttk.Label(
            schedule,
            text="매분은 초가 0일 때, 매시간은 정각에 실행합니다. 간격은 0시 0분부터 맞춥니다.",
            wraplength=640,
        ).grid(row=1, column=0, columnspan=4, sticky="w", pady=(8, 0))

        click = ttk.LabelFrame(settings, text="클릭", padding=10)
        click.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(click, textvariable=self.cursor_var).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Checkbutton(click, text="클릭 사용", variable=self.click_enabled).grid(
            row=1, column=0, sticky="w", pady=(8, 0)
        )
        ttk.Label(click, text="X").grid(row=1, column=1, padx=(12, 4), pady=(8, 0))
        ttk.Entry(click, width=8, textvariable=self.click_x).grid(row=1, column=2, pady=(8, 0))
        ttk.Label(click, text="Y").grid(row=1, column=3, padx=(8, 4), pady=(8, 0))
        ttk.Entry(click, width=8, textvariable=self.click_y).grid(row=1, column=4, pady=(8, 0))
        ttk.Button(click, text="이 위치를 클릭 좌표로", command=self.capture_click).grid(
            row=1, column=5, padx=(12, 0), pady=(8, 0)
        )
        ttk.Label(click, text="클릭 후 대기(ms)").grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(click, width=8, textvariable=self.focus_delay_ms).grid(
            row=2, column=2, sticky="w", pady=(8, 0)
        )
        ttk.Button(click, text="클릭만 시험", command=self.test_click).grid(
            row=2, column=5, padx=(12, 0), pady=(8, 0)
        )

        preset = ttk.LabelFrame(settings, text="좌표 프리셋", padding=10)
        preset.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        preset.columnconfigure(0, weight=1)
        preset.columnconfigure(1, weight=1)
        self.preset_list = tk.Listbox(
            preset, height=4, width=36, exportselection=False, font=(UI_FONT, 10)
        )
        self.preset_list.grid(row=0, column=0, columnspan=4, sticky="ew")
        self.preset_list.bind("<<ListboxSelect>>", self._on_preset_select)
        ttk.Label(preset, text="이름").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(preset, textvariable=self.preset_name).grid(
            row=1, column=1, columnspan=3, sticky="ew", pady=(8, 0)
        )
        ttk.Button(preset, text="현재 좌표 저장", command=self.save_preset).grid(
            row=2, column=0, sticky="w", pady=(8, 0)
        )
        ttk.Button(preset, text="불러오기", command=self.load_preset).grid(
            row=2, column=1, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Button(preset, text="삭제", command=self.delete_preset).grid(
            row=2, column=2, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Button(preset, text="화면에 표시", command=self.show_marks).grid(
            row=3, column=0, sticky="w", pady=(8, 0)
        )
        ttk.Button(preset, text="표시 끄기", command=self.hide_marks).grid(
            row=3, column=1, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Label(
            preset,
            text="빨간 십자 중심이 클릭 픽셀이고, 파란 사각형이 감시 영역입니다. 표시는 클릭을 가로채지 않습니다.",
            wraplength=640,
        ).grid(row=4, column=0, columnspan=4, sticky="w", pady=(8, 0))

        text_box = ttk.LabelFrame(settings, text="입력할 텍스트", padding=10)
        text_box.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        text_box.columnconfigure(0, weight=1)
        self.text = scrolledtext.ScrolledText(
            text_box, height=3, width=36, wrap="word", font=(UI_FONT, 10)
        )
        self.text.grid(row=0, column=0, sticky="ew")
        ttk.Checkbutton(
            text_box,
            text=(
                "입력 전에 내용 지우기 (Command+A 후 Delete)"
                if sys.platform == "darwin"
                else "입력 전에 내용 지우기 (Ctrl+A 후 Delete)"
            ),
            variable=self.clear_before_type,
        ).grid(row=1, column=0, sticky="w", pady=(8, 0))

        enter = ttk.LabelFrame(settings, text="엔터", padding=10)
        enter.grid(row=4, column=0, sticky="ew", pady=(0, 8))
        ttk.Radiobutton(
            enter,
            text="시간이 되면 바로 엔터",
            value="time",
            variable=self.enter_mode,
        ).grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(
            enter,
            text="특정 위치에 기준 화면이 나타나면 엔터",
            value="screen",
            variable=self.enter_mode,
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        self.watch = ttk.Frame(enter)
        self.watch.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        ttk.Label(self.watch, text="X").grid(row=0, column=0)
        ttk.Entry(self.watch, width=8, textvariable=self.watch_x).grid(row=0, column=1)
        ttk.Label(self.watch, text="Y").grid(row=0, column=2, padx=(8, 4))
        ttk.Entry(self.watch, width=8, textvariable=self.watch_y).grid(row=0, column=3)
        ttk.Label(self.watch, text="가로").grid(row=0, column=4, padx=(8, 4))
        ttk.Entry(self.watch, width=6, textvariable=self.watch_w).grid(row=0, column=5)
        ttk.Label(self.watch, text="세로").grid(row=0, column=6, padx=(8, 4))
        ttk.Entry(self.watch, width=6, textvariable=self.watch_h).grid(row=0, column=7)
        ttk.Button(self.watch, text="이 위치를 감시 중심으로", command=self.capture_watch).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(8, 0)
        )
        ttk.Button(self.watch, text="기준 화면 캡처", command=self.capture_reference).grid(
            row=1, column=4, columnspan=2, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Button(self.watch, text="지금 화면과 비교", command=self.compare_reference).grid(
            row=1, column=6, columnspan=2, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Label(self.watch, text="제한 시간(초)").grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Entry(self.watch, width=8, textvariable=self.watch_timeout_sec).grid(
            row=2, column=2, columnspan=2, sticky="w", pady=(8, 0)
        )
        ttk.Label(self.watch, text="허용 오차 0~80").grid(
            row=2, column=4, columnspan=2, sticky="w", padx=(8, 0), pady=(8, 0)
        )
        ttk.Entry(self.watch, width=6, textvariable=self.watch_tolerance).grid(
            row=2, column=6, sticky="w", pady=(8, 0)
        )
        ttk.Label(
            self.watch,
            text="원하는 것이 화면에 나온 상태에서 기준 화면을 캡처하세요. 글 입력 뒤에 그 화면이 보여야 엔터를 누릅니다.",
            wraplength=640,
        ).grid(row=3, column=0, columnspan=8, sticky="ew", pady=(8, 0))

        actions = ttk.Frame(outer)
        actions.grid(row=1, column=0, sticky="ew", pady=(8, 8))
        self.once_button = ttk.Button(actions, text="한 번 실행", command=self.run_once)
        self.once_button.grid(row=0, column=0, padx=(0, 8))
        self.start_button = ttk.Button(actions, text="예약 시작", command=self.start)
        self.start_button.grid(row=0, column=1, padx=(0, 8))
        self.stop_button = ttk.Button(actions, text="정지", command=self.stop)
        self.stop_button.grid(row=0, column=2)
        ttk.Label(actions, textvariable=self.status_var).grid(row=0, column=3, padx=(16, 0))

        log_frame = ttk.LabelFrame(outer, text="기록", padding=10)
        log_frame.grid(row=2, column=0, sticky="ew")
        log_frame.columnconfigure(0, weight=1)
        self.log = scrolledtext.ScrolledText(
            log_frame, height=6, width=36, wrap="word", font=(UI_FONT, 10)
        )
        self.log.grid(row=0, column=0, sticky="nsew")

    def _load(self) -> None:
        try:
            config = load_config(CONFIG_PATH)
        except (OSError, ValueError) as error:
            messagebox.showerror("설정", f"설정을 읽지 못해 기본값을 사용합니다.\n{error}")
            config = MacroConfig()
        self._apply(config)
        with self._config_lock:
            self._config = config

    def _apply(self, config: MacroConfig) -> None:
        self.schedule_mode.set(config.schedule_mode)
        self.schedule_every.set(str(config.schedule_every))
        self.click_enabled.set(config.click_enabled)
        self.click_x.set(str(config.click_x))
        self.click_y.set(str(config.click_y))
        self.focus_delay_ms.set(str(config.focus_delay_ms))
        self.clear_before_type.set(config.clear_before_type)
        self.enter_mode.set(config.enter_mode)
        self.watch_x.set(str(config.watch_x))
        self.watch_y.set(str(config.watch_y))
        self.watch_w.set(str(config.watch_w))
        self.watch_h.set(str(config.watch_h))
        self.watch_timeout_sec.set(str(config.watch_timeout_sec))
        self.watch_tolerance.set(str(config.watch_tolerance))
        self.text.delete("1.0", "end")
        self.text.insert("1.0", config.text)
        self._presets = list(config.presets)
        self._show_watch_mark = config.watch_x != 0 or config.watch_y != 0
        self._refresh_preset_list()

    def read_form(self, silent: bool) -> MacroConfig | None:
        try:
            config = MacroConfig(
                schedule_mode=self.schedule_mode.get(),
                schedule_every=self.schedule_every.get(),
                click_enabled=bool(self.click_enabled.get()),
                click_x=self.click_x.get(),
                click_y=self.click_y.get(),
                focus_delay_ms=self.focus_delay_ms.get(),
                clear_before_type=bool(self.clear_before_type.get()),
                text=self.text.get("1.0", "end-1c"),
                enter_mode=self.enter_mode.get(),
                watch_x=self.watch_x.get(),
                watch_y=self.watch_y.get(),
                watch_w=self.watch_w.get(),
                watch_h=self.watch_h.get(),
                watch_timeout_sec=self.watch_timeout_sec.get(),
                watch_tolerance=self.watch_tolerance.get(),
                presets=list(self._presets),
            ).normalized()
        except ValueError as error:
            if not silent:
                messagebox.showerror("설정", str(error))
            return None
        return config

    def publish(self, save: bool, silent: bool) -> MacroConfig | None:
        config = self.read_form(silent=silent)
        if config is None:
            return None
        with self._config_lock:
            self._config = config
        if save:
            try:
                save_config(CONFIG_PATH, config)
            except OSError as error:
                if not silent:
                    messagebox.showerror("설정", f"설정을 저장하지 못했습니다.\n{error}")
                return None
        return config

    def snapshot(self) -> MacroConfig:
        with self._config_lock:
            return self._config

    def _install_hotkeys(self) -> None:
        try:
            from pynput import keyboard
        except ImportError:
            self._log_line("pynput이 없어 전역 단축키는 꺼져 있습니다.")
            return

        mapping = {
            keyboard.Key.f6: "capture_click",
            keyboard.Key.f7: "capture_watch",
            keyboard.Key.f8: "toggle",
            keyboard.Key.f9: "emergency",
            keyboard.Key.esc: "emergency",
        }

        def on_press(key: object) -> None:
            action = mapping.get(key)
            if action:
                self.root.after(0, lambda name=action: self._hotkey(name))

        try:
            self.listener = keyboard.Listener(on_press=on_press)
            self.listener.start()
        except Exception as error:
            self.listener = None
            self._log_line(f"전역 단축키를 켜지 못했습니다. 창의 버튼은 사용할 수 있습니다. {error}")

    def _hotkey(self, action: str) -> None:
        import time

        if action == "emergency":
            self._emergency_stop()
            return
        now = time.monotonic()
        if now - self._last_hotkey < HOTKEY_GAP_SEC:
            return
        self._last_hotkey = now
        if action == "capture_click":
            self.capture_click()
        elif action == "capture_watch":
            self.capture_watch()
        elif action == "toggle":
            if self.engine.is_running():
                self.stop()
            else:
                self.start()
        elif action == "stop":
            self.stop()

    def _emergency_stop(self) -> None:
        self._recover("ESC로 멈췄습니다. 마우스 버튼을 떼고 화면 표시를 껐습니다.")

    def _recover(self, message: str) -> None:
        import time

        from macro_app.host import release_left_button

        now = time.monotonic()
        if now - self._last_emergency < 0.3:
            return
        self._last_emergency = now
        release_left_button()
        self.marks.hide()
        if self.engine.is_running():
            self.engine.stop()
        self._log_line(message)
        self._refresh_buttons()

    def capture_click(self) -> None:
        try:
            x, y = get_cursor_pos()
        except OSError as error:
            messagebox.showerror("클릭", str(error))
            return
        self.click_x.set(str(x))
        self.click_y.set(str(y))
        self._log_line(f"클릭 위치를 저장했습니다. ({x}, {y})")
        self.publish(save=True, silent=True)
        self._show_marks(include_watch=self._show_watch_mark)

    def capture_watch(self) -> None:
        try:
            x, y = get_cursor_pos()
            width = max(1, int(self.watch_w.get()))
            height = max(1, int(self.watch_h.get()))
        except (OSError, ValueError) as error:
            messagebox.showerror("감시 영역", f"감시 영역을 정하지 못했습니다.\n{error}")
            return
        self.watch_x.set(str(x - width // 2))
        self.watch_y.set(str(y - height // 2))
        self._show_watch_mark = True
        self._log_line(f"감시 영역을 저장했습니다. ({self.watch_x.get()}, {self.watch_y.get()}) {width}x{height}")
        self.publish(save=True, silent=True)
        self._show_marks(include_watch=True)

    def capture_reference(self) -> None:
        config = self.publish(save=True, silent=False)
        if config is None:
            return
        try:
            width, height = save_reference(
                REFERENCE_PATH, config.watch_x, config.watch_y, config.watch_w, config.watch_h
            )
        except OSError as error:
            messagebox.showerror("기준 화면", str(error))
            return
        self._log_line(f"기준 화면을 저장했습니다. {width}x{height}  {REFERENCE_PATH.name}")

    def compare_reference(self) -> None:
        config = self.read_form(silent=False)
        if config is None:
            return
        if not REFERENCE_PATH.exists():
            messagebox.showerror("기준 화면", "기준 화면이 없습니다. 먼저 캡처하세요.")
            return
        try:
            reference = load_reference(REFERENCE_PATH)
            current = grab_region(config.watch_x, config.watch_y, config.watch_w, config.watch_h)
            difference = mean_channel_diff(current, reference)
        except (OSError, ValueError) as error:
            messagebox.showerror("기준 화면", str(error))
            return
        matched = difference <= config.watch_tolerance
        state = "일치" if matched else "불일치"
        self._log_line(
            f"현재 차이 {difference:.1f}. 허용 오차 {config.watch_tolerance} 이하면 엔터 조건입니다. 지금은 {state}입니다."
        )

    def save_preset(self) -> None:
        config = self.read_form(silent=False)
        if config is None:
            return
        try:
            preset = PointPreset(
                name=self.preset_name.get(),
                click_x=config.click_x,
                click_y=config.click_y,
                watch_x=config.watch_x,
                watch_y=config.watch_y,
                watch_w=config.watch_w,
                watch_h=config.watch_h,
            ).normalized()
        except ValueError as error:
            messagebox.showerror("프리셋", str(error))
            return
        if any(item.name == preset.name for item in self._presets):
            replace = messagebox.askyesno("프리셋", f"'{preset.name}' 좌표를 지금 값으로 바꿀까요?")
            if not replace:
                return
            self._presets = [preset if item.name == preset.name else item for item in self._presets]
        else:
            self._presets.append(preset)
        self._refresh_preset_list(select=preset.name)
        if self.publish(save=True, silent=False) is None:
            return
        self._show_watch_mark = True
        self._show_marks(include_watch=True)
        self._log_line(f"프리셋 '{preset.name}'에 좌표를 저장했습니다. ({preset.click_x}, {preset.click_y})")

    def load_preset(self) -> None:
        preset = self._selected_preset()
        if preset is None:
            messagebox.showerror("프리셋", "불러올 프리셋을 선택하세요.")
            return
        self.click_x.set(str(preset.click_x))
        self.click_y.set(str(preset.click_y))
        self.watch_x.set(str(preset.watch_x))
        self.watch_y.set(str(preset.watch_y))
        self.watch_w.set(str(preset.watch_w))
        self.watch_h.set(str(preset.watch_h))
        self.preset_name.set(preset.name)
        self._show_watch_mark = True
        if self.publish(save=True, silent=False) is None:
            return
        self._show_marks(include_watch=True)
        self._log_line(f"프리셋 '{preset.name}' 좌표를 불러왔습니다. ({preset.click_x}, {preset.click_y})")

    def delete_preset(self) -> None:
        preset = self._selected_preset()
        if preset is None:
            messagebox.showerror("프리셋", "삭제할 프리셋을 선택하세요.")
            return
        if not messagebox.askyesno("프리셋", f"'{preset.name}' 프리셋을 삭제할까요?"):
            return
        self._presets = [item for item in self._presets if item.name != preset.name]
        self._refresh_preset_list()
        self.preset_name.set("")
        if self.publish(save=True, silent=False) is None:
            return
        self._log_line(f"프리셋 '{preset.name}'을 삭제했습니다.")

    def show_marks(self) -> None:
        self._show_watch_mark = True
        self._show_marks(include_watch=True)

    def hide_marks(self) -> None:
        self.marks.hide()
        self._log_line("좌표 표시를 껐습니다.")

    def _show_marks(self, include_watch: bool) -> None:
        config = self.read_form(silent=True)
        if config is None:
            self._log_line("좌표 표시를 하지 못했습니다. 숫자 칸을 확인하세요.")
            return
        watch = None
        if include_watch:
            watch = (config.watch_x, config.watch_y, config.watch_w, config.watch_h)
        try:
            self.marks.show((config.click_x, config.click_y), watch)
        except OSError as error:
            self._log_line(f"좌표 표시를 띄우지 못했습니다. {error}")
            return
        if watch is None:
            self._log_line(f"화면에 클릭 좌표 ({config.click_x}, {config.click_y})를 표시했습니다.")
        else:
            self._log_line(
                f"화면에 클릭 ({config.click_x}, {config.click_y}), "
                f"감시 ({config.watch_x}, {config.watch_y}) {config.watch_w}×{config.watch_h}를 표시했습니다."
            )

    def _refresh_preset_list(self, select: str | None = None) -> None:
        self.preset_list.delete(0, "end")
        chosen = None
        for index, preset in enumerate(self._presets):
            self.preset_list.insert("end", f"{preset.name}  ({preset.click_x}, {preset.click_y})")
            if preset.name == select:
                chosen = index
        if chosen is not None:
            self.preset_list.selection_set(chosen)
            self.preset_list.see(chosen)
            self.preset_name.set(select or "")

    def _selected_preset(self) -> PointPreset | None:
        selected = self.preset_list.curselection()
        if not selected:
            return None
        index = int(selected[0])
        if index < 0 or index >= len(self._presets):
            return None
        return self._presets[index]

    def _on_preset_select(self, _event: object) -> None:
        preset = self._selected_preset()
        if preset is not None:
            self.preset_name.set(preset.name)

    def test_click(self) -> None:
        if not self._prepare(confirm_corner=True):
            return
        self.engine.test_click()

    def run_once(self) -> None:
        if not self._prepare(confirm_corner=True):
            return
        if not self._confirm_screen_mode():
            return
        self.engine.run_once()

    def start(self) -> None:
        if self.engine.is_running():
            return
        if not self._prepare(confirm_corner=True):
            return
        if not self._confirm_screen_mode():
            return
        self.engine.start()
        self._refresh_buttons()

    def stop(self) -> None:
        self._recover("멈췄습니다. 마우스 버튼을 떼고 화면 표시를 껐습니다.")

    def _prepare(self, confirm_corner: bool) -> bool:
        config = self.publish(save=True, silent=False)
        if config is None:
            return False
        if (
            confirm_corner
            and config.click_enabled
            and config.click_x == 0
            and config.click_y == 0
        ):
            return messagebox.askyesno(
                "클릭 위치",
                "클릭 위치가 (0, 0)입니다. 이 좌표로 실행할까요?",
            )
        return True

    def _confirm_screen_mode(self) -> bool:
        config = self.snapshot()
        if config.enter_mode != "screen" or REFERENCE_PATH.exists():
            return True
        return messagebox.askyesno(
            "기준 화면",
            "기준 화면이 없습니다. 클릭과 글 입력은 하고, 엔터는 누르지 않습니다. 계속할까요?",
        )

    def _emit_log(self, message: str) -> None:
        self.events.put(("log", message))

    def _emit_status(self, message: str) -> None:
        self.events.put(("status", message))

    def _log_line(self, message: str) -> None:
        from datetime import datetime

        self.log.insert("end", f"{datetime.now().strftime('%H:%M:%S')}  {message}\n")
        line_count = int(self.log.index("end-1c").split(".")[0])
        if line_count > 300:
            self.log.delete("1.0", f"{line_count - 300}.0")
        self.log.see("end")

    def _poll(self) -> None:
        if self.engine.is_running():
            self.publish(save=False, silent=True)
        try:
            while True:
                kind, message = self.events.get_nowait()
                if kind == "log":
                    self._log_line(message)
                else:
                    self.status_var.set(message)
        except queue.Empty:
            pass
        self._refresh_buttons()
        self.root.after(100, self._poll)

    def _refresh_buttons(self) -> None:
        running = self.engine.is_running()
        self.start_button.configure(state="disabled" if running else "normal")
        self.stop_button.configure(state="normal" if running else "disabled")

    def _track_cursor(self) -> None:
        try:
            x, y = get_cursor_pos()
            self.cursor_var.set(f"현재 마우스  {x}, {y}")
        except OSError:
            self.cursor_var.set("현재 마우스  위치를 읽지 못했습니다")
        self.root.after(100, self._track_cursor)

    def _close(self) -> None:
        self.engine.stop()
        self.marks.destroy()
        self.root.unbind_all("<MouseWheel>")
        self.publish(save=True, silent=True)
        if self.listener is not None:
            try:
                self.listener.stop()
            except Exception:
                pass
        self.root.destroy()


def run() -> None:
    missing: list[str] = []
    try:
        import PIL  # noqa: F401
    except ImportError:
        missing.append("Pillow")
    try:
        import pynput  # noqa: F401
    except ImportError:
        missing.append("pynput")
    root = tk.Tk()
    if missing:
        root.withdraw()
        messagebox.showerror(
            "설치 필요",
            "다음 패키지가 필요합니다: "
            + ", ".join(missing)
            + "\n\n이 폴더에서 다음을 실행하세요.\npy -3 -m pip install -r requirements.txt",
        )
        root.destroy()
        return
    root.option_add("*Font", (UI_FONT, 10))
    MacroApp(root)
    root.mainloop()
