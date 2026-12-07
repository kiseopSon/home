"""설정과 기준 화면 파일 위치."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
REFERENCE_PATH = ROOT / "watch_ref.png"
