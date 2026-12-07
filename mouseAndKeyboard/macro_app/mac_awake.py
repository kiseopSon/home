"""예약 중에는 잠자기만 막고, 화면은 꺼질 수 있게 한다."""

from __future__ import annotations

import subprocess

# -i 는 유휴 잠자기 방지. -d 는 화면 끄기 방지라서 넣지 않는다.
CAFFEINATE_COMMAND = ["/usr/bin/caffeinate", "-i"]


class SystemStayAwake:
    def __init__(self) -> None:
        self._process: subprocess.Popen[bytes] | None = None

    def acquire(self) -> None:
        if self._process is not None and self._process.poll() is None:
            return
        try:
            self._process = subprocess.Popen(
                CAFFEINATE_COMMAND,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as error:
            self._process = None
            raise OSError("절전 방지를 켜지 못했습니다.") from error

    def pulse(self, force: bool = False) -> None:
        if self._process is not None and self._process.poll() is not None:
            self._process = None
            self.acquire()

    def release(self) -> None:
        process = self._process
        self._process = None
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
