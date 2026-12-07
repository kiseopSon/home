"""매크로 설정 읽기, 검증, 저장."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


def _parse_int(value: object, label: str, low: int, high: int) -> int:
    text = str(value).strip()
    try:
        number = int(text)
    except (TypeError, ValueError):
        raise ValueError(f"{label}에는 정수를 입력하세요.") from None
    if number < low or number > high:
        raise ValueError(f"{label} 범위는 {low}부터 {high}까지입니다.")
    return number


@dataclass
class PointPreset:
    name: str
    click_x: int = 0
    click_y: int = 0
    watch_x: int = 0
    watch_y: int = 0
    watch_w: int = 120
    watch_h: int = 40

    def normalized(self) -> PointPreset:
        name = str(self.name).strip()
        if not name:
            raise ValueError("프리셋 이름을 입력하세요.")
        if len(name) > 40:
            raise ValueError("프리셋 이름은 40자까지입니다.")
        return PointPreset(
            name=name,
            click_x=_parse_int(self.click_x, "클릭 X", -32000, 32000),
            click_y=_parse_int(self.click_y, "클릭 Y", -32000, 32000),
            watch_x=_parse_int(self.watch_x, "감시 X", -32000, 32000),
            watch_y=_parse_int(self.watch_y, "감시 Y", -32000, 32000),
            watch_w=_parse_int(self.watch_w, "감시 가로", 1, 2000),
            watch_h=_parse_int(self.watch_h, "감시 세로", 1, 2000),
        )


def _parse_presets(raw: object) -> list[PointPreset]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("프리셋 형식이 올바르지 않습니다.")
    presets: list[PointPreset] = []
    for item in raw:
        if isinstance(item, PointPreset):
            presets.append(item)
            continue
        if not isinstance(item, dict):
            raise ValueError("프리셋 형식이 올바르지 않습니다.")
        presets.append(
            PointPreset(
                name=str(item.get("name", "")),
                click_x=item.get("click_x", 0),
                click_y=item.get("click_y", 0),
                watch_x=item.get("watch_x", 0),
                watch_y=item.get("watch_y", 0),
                watch_w=item.get("watch_w", 120),
                watch_h=item.get("watch_h", 40),
            )
        )
    return presets


@dataclass
class MacroConfig:
    schedule_mode: str = "minute"
    schedule_every: int = 1
    click_enabled: bool = True
    click_x: int = 0
    click_y: int = 0
    focus_delay_ms: int = 250
    clear_before_type: bool = False
    text: str = ""
    enter_mode: str = "time"
    watch_x: int = 0
    watch_y: int = 0
    watch_w: int = 120
    watch_h: int = 40
    watch_timeout_sec: int = 30
    watch_tolerance: int = 20
    presets: list[PointPreset] = field(default_factory=list)

    def normalized(self) -> MacroConfig:
        schedule_mode = self.schedule_mode if self.schedule_mode in ("minute", "hour") else "minute"
        enter_mode = self.enter_mode if self.enter_mode in ("time", "screen") else "time"
        every_high = 24 if schedule_mode == "hour" else 60
        return MacroConfig(
            schedule_mode=schedule_mode,
            schedule_every=_parse_int(self.schedule_every, "간격", 1, every_high),
            click_enabled=bool(self.click_enabled),
            click_x=_parse_int(self.click_x, "클릭 X", -32000, 32000),
            click_y=_parse_int(self.click_y, "클릭 Y", -32000, 32000),
            focus_delay_ms=_parse_int(self.focus_delay_ms, "클릭 후 대기", 0, 5000),
            clear_before_type=bool(self.clear_before_type),
            text=str(self.text),
            enter_mode=enter_mode,
            watch_x=_parse_int(self.watch_x, "감시 X", -32000, 32000),
            watch_y=_parse_int(self.watch_y, "감시 Y", -32000, 32000),
            watch_w=_parse_int(self.watch_w, "감시 가로", 1, 2000),
            watch_h=_parse_int(self.watch_h, "감시 세로", 1, 2000),
            watch_timeout_sec=_parse_int(self.watch_timeout_sec, "제한 시간", 1, 600),
            watch_tolerance=_parse_int(self.watch_tolerance, "허용 오차", 0, 80),
            presets=[item.normalized() for item in _parse_presets(self.presets)],
        )

    @classmethod
    def from_dict(cls, data: dict) -> MacroConfig:
        raw_presets = data.get("presets", [])
        known = {
            key: data[key]
            for key in cls.__dataclass_fields__
            if key in data and key != "presets"
        }
        config = cls(**known)
        config.presets = _parse_presets(raw_presets)
        return config.normalized()

    def to_dict(self) -> dict:
        return asdict(self)


def load_config(path: Path) -> MacroConfig:
    if not path.exists():
        return MacroConfig()
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("설정 파일 형식이 올바르지 않습니다.")
    return MacroConfig.from_dict(raw)


def save_config(path: Path, config: MacroConfig) -> None:
    path.write_text(
        json.dumps(config.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
