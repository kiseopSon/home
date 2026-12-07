"""macOS 화면 위의 클릭 점과 감시 영역.

창은 클릭을 받지 않고, 화면 기록에도 잡히지 않는다.
"""

from __future__ import annotations

import threading

from Cocoa import (
    NSBackingStoreBuffered,
    NSBezierPath,
    NSColor,
    NSFont,
    NSFontAttributeName,
    NSForegroundColorAttributeName,
    NSScreen,
    NSStatusWindowLevel,
    NSString,
    NSView,
    NSWindow,
    NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorFullScreenAuxiliary,
    NSWindowCollectionBehaviorIgnoresCycle,
    NSWindowCollectionBehaviorStationary,
    NSWindowSharingNone,
    NSWindowStyleMaskBorderless,
    NSUnionRect,
)

_current: "MacMarks | None" = None


def suspend_marks() -> bool:
    marks = _current
    if marks is None or not marks.visible:
        return False
    marks.call_on_main(lambda: marks.hide(temporary=True), wait=True)
    return True


def resume_marks() -> None:
    marks = _current
    if marks is None or not marks.resume_after_click:
        return
    marks.resume_after_click = False
    marks.call_on_main(marks.reveal, wait=False)


class MarkView(NSView):
    def isFlipped(self) -> bool:  # noqa: N802
        return True

    def drawRect_(self, _rect) -> None:  # noqa: N802
        marks = _current
        if marks is None or self.window() is None:
            return
        if marks.click is not None:
            x, y = _quartz_to_view(marks.click[0], marks.click[1], self.window())
            _stroke_oval(x, y, 16, _color(1.0, 0.231, 0.188))
            _stroke_line(x - 28, y, x + 28, y, _color(1.0, 0.231, 0.188))
            _stroke_line(x, y - 28, x, y + 28, _color(1.0, 0.231, 0.188))
            _fill_oval(x, y, 2, _color(1.0, 0.231, 0.188))
            _label(x + 22, y - 28, f"클릭 {marks.click[0]}, {marks.click[1]}", self.bounds().size.width)
        if marks.watch is not None:
            left, top = _quartz_to_view(marks.watch[0], marks.watch[1], self.window())
            color = _color(0.176, 0.490, 1.0)
            path = NSBezierPath.bezierPathWithRect_(((left, top), (marks.watch[2], marks.watch[3])))
            path.setLineWidth_(3)
            color.setStroke()
            path.stroke()
            text = f"감시 {marks.watch[0]}, {marks.watch[1]}  {marks.watch[2]}×{marks.watch[3]}"
            _label(left, top - 24, text, self.bounds().size.width)


def _color(red: float, green: float, blue: float) -> NSColor:
    return NSColor.colorWithCalibratedRed_green_blue_alpha_(red, green, blue, 1.0)


def _stroke_oval(x: float, y: float, radius: float, color: NSColor) -> None:
    path = NSBezierPath.bezierPathWithOvalInRect_(
        ((x - radius, y - radius), (radius * 2, radius * 2))
    )
    path.setLineWidth_(3)
    color.setStroke()
    path.stroke()


def _fill_oval(x: float, y: float, radius: float, color: NSColor) -> None:
    path = NSBezierPath.bezierPathWithOvalInRect_(
        ((x - radius, y - radius), (radius * 2, radius * 2))
    )
    color.setFill()
    path.fill()


def _stroke_line(x1: float, y1: float, x2: float, y2: float, color: NSColor) -> None:
    path = NSBezierPath.bezierPath()
    path.moveToPoint_((x1, y1))
    path.lineToPoint_((x2, y2))
    path.setLineWidth_(2)
    color.setStroke()
    path.stroke()


def _label(x: float, y: float, text: str, canvas_width: float) -> None:
    font = NSFont.fontWithName_size_("Apple SD Gothic Neo", 12) or NSFont.systemFontOfSize_(12)
    attributes = {
        NSFontAttributeName: font,
        NSForegroundColorAttributeName: NSColor.whiteColor(),
    }
    value = NSString.stringWithString_(text)
    size = value.sizeWithAttributes_(attributes)
    box_width = float(size.width) + 12
    box_height = float(size.height) + 6
    if x + box_width > canvas_width:
        x = max(0, x - box_width - 44)
    if y < 0:
        y += 52
    _color(0.067, 0.067, 0.067).setFill()
    NSBezierPath.fillRect_(((x, y), (box_width, box_height)))
    value.drawAtPoint_withAttributes_((x + 6, y + 3), attributes)


def _quartz_to_view(x: float, y: float, window: NSWindow) -> tuple[float, float]:
    primary = NSScreen.mainScreen().frame().size.height
    cocoa_x = x
    cocoa_y = primary - y
    frame = window.frame()
    local_x = cocoa_x - frame.origin.x
    local_y = frame.size.height - (cocoa_y - frame.origin.y)
    return local_x, local_y


class MacMarks:
    def __init__(self, root: object = None) -> None:
        global _current
        self.root = root
        self.window = None
        self.view = None
        self.visible = False
        self.resume_after_click = False
        self.click: tuple[int, int] | None = None
        self.watch: tuple[int, int, int, int] | None = None
        _current = self

    def show(
        self,
        click: tuple[int, int] | None,
        watch: tuple[int, int, int, int] | None,
    ) -> None:
        self.click = click
        self.watch = watch
        self._ensure_window()
        self.view.setNeedsDisplay_(True)
        self.window.orderFrontRegardless()
        self.visible = True
        self.resume_after_click = False

    def hide(self, temporary: bool = False) -> None:
        self.resume_after_click = bool(temporary and self.visible)
        if self.window is not None:
            self.window.orderOut_(None)
        self.visible = False

    def reveal(self) -> None:
        if self.window is None:
            return
        self.window.orderFrontRegardless()
        self.visible = True

    def destroy(self) -> None:
        window = self.window
        self.window = None
        self.view = None
        self.visible = False
        self.resume_after_click = False
        if window is not None:
            window.orderOut_(None)
            window.close()

    def call_on_main(self, action, wait: bool) -> None:
        if threading.current_thread() is threading.main_thread() or self.root is None:
            action()
            return
        if not wait:
            self.root.after(0, action)
            return
        done = threading.Event()
        errors: list[BaseException] = []

        def work() -> None:
            try:
                action()
            except BaseException as error:
                errors.append(error)
            finally:
                done.set()

        self.root.after(0, work)
        done.wait(2)
        if errors:
            raise errors[0]

    def _ensure_window(self) -> None:
        if self.window is not None:
            self._place_window()
            return
        frame = _union_frame()
        window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame,
            NSWindowStyleMaskBorderless,
            NSBackingStoreBuffered,
            False,
        )
        window.setOpaque_(False)
        window.setBackgroundColor_(NSColor.clearColor())
        window.setLevel_(NSStatusWindowLevel)
        window.setIgnoresMouseEvents_(True)
        window.setSharingType_(NSWindowSharingNone)
        window.setHidesOnDeactivate_(False)
        window.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorStationary
            | NSWindowCollectionBehaviorFullScreenAuxiliary
            | NSWindowCollectionBehaviorIgnoresCycle
        )
        view = MarkView.alloc().initWithFrame_(((0, 0), (frame.size.width, frame.size.height)))
        window.setContentView_(view)
        self.window = window
        self.view = view
        self._place_window()

    def _place_window(self) -> None:
        frame = _union_frame()
        self.window.setFrame_display_(frame, False)
        self.view.setFrame_(((0, 0), (frame.size.width, frame.size.height)))


def _union_frame():
    screens = NSScreen.screens()
    if not screens:
        raise OSError("화면을 찾지 못했습니다.")
    frame = screens[0].frame()
    for screen in screens[1:]:
        frame = NSUnionRect(frame, screen.frame())
    return frame
