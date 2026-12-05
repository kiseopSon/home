"""Generate a matched application configuration and Caddy reverse proxy."""
import argparse
import json
import secrets
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
from fsops import default_state_dir, private_open
from server import valid_domain


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("domain")
    parser.add_argument("storage_root", type=Path)
    parser.add_argument("--state", type=Path, default=default_state_dir())
    args = parser.parse_args()
    domain = args.domain.encode("idna").decode().lower()
    if not valid_domain(domain):
        parser.error("도메인 이름만 입력하세요. 예: drive.example.com")
    storage = args.storage_root.expanduser().resolve()
    state = args.state.expanduser().resolve()
    if not storage.is_dir():
        parser.error("저장소로 사용할 폴더를 먼저 만드세요.")
    if storage in (state, *state.parents) or storage in (APP, *APP.parents):
        parser.error("앱 경로와 상태 경로는 공유 폴더 밖에 두세요.")
    config_path = APP / "config.toml"
    proxy_path = APP / "Caddyfile"
    if config_path.exists() or proxy_path.exists():
        parser.error("config.toml 또는 Caddyfile이 이미 있습니다. 기존 설정을 편집하세요.")
    key = secrets.token_hex(32)
    config = (
        f"domain = {json.dumps(domain)}\n"
        f"storage_root = {json.dumps(str(storage), ensure_ascii=False)}\n"
        f"state_directory = {json.dumps(str(state), ensure_ascii=False)}\n"
        f'proxy_key = "{key}"\n'
        "public_port = 8765\nadmin_port = 8766\n"
        "max_upload_gib = 20\nscan_interval_seconds = 300\n"
    )
    proxy = f"""{domain} {{
    reverse_proxy 127.0.0.1:8765 {{
        header_up Host {domain}
        header_up X-HomeDrive-IP {{http.request.remote.host}}
        header_up X-HomeDrive-Key {key}
    }}
}}
"""
    for path, content in ((config_path, config), (proxy_path, proxy)):
        with open(path, "x", encoding="utf-8", opener=private_open) as file:
            file.write(content)
    print(f"설정 생성 완료 · https://{domain}/ · http://127.0.0.1:8766/")
    print(f"storage_root = {storage}")
    print(f"state_directory = {state}")


if __name__ == "__main__":
    main()
