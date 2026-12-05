"""Recoverable file removal backed by a hidden directory on the same filesystem."""
import datetime
import json
import logging
import os
import re
import secrets
import shutil
import stat
import threading

from archives import ArchiveError, publish_folder
from fsops import has_mount, mkdir

TRASH_NAME = ".homedrive-trash"
RETENTION = 20 * 24 * 60 * 60


class Trash:
    def __init__(self, drive):
        self.drive = drive
        self.lock = threading.Lock()
        self.root = drive.root / TRASH_NAME
        mkdir(self.root, 0o700, exist_ok=True)
        threading.Thread(target=self.sweep, name="trash-expiry", daemon=True).start()

    @staticmethod
    def now():
        return int(datetime.datetime.now(datetime.timezone.utc).timestamp())

    def sweep(self):
        wake = threading.Event()
        while True:
            try:
                self.list()
            except OSError:
                logging.exception("Trash cleanup failed")
            wake.wait(900)

    def entries(self, now):
        for folder in self.root.iterdir():
            if not re.fullmatch(r"[a-f0-9]{32}", folder.name) or folder.is_symlink() or not folder.is_dir():
                continue
            try:
                data = json.loads((folder / "item.json").read_text(encoding="utf-8"))
                data["id"] = folder.name
                expired = data["expires"] <= now
            except (FileNotFoundError, TypeError, ValueError, KeyError):
                # Preserve data if a metadata file is damaged or manually removed.
                if not (folder / "file").exists():
                    shutil.rmtree(folder)
                continue
            if expired or not (folder / "file").exists():
                if not has_mount(folder):
                    shutil.rmtree(folder)
            else:
                yield data

    def list(self):
        with self.lock:
            return sorted(self.entries(self.now()), key=lambda item: item["deleted"], reverse=True)

    def move(self, parts):
        name = parts[-1]
        with self.lock, self.drive.index_lock, self.drive.directory(parts[:-1]) as parent:
            target = parent / name
            info = target.lstat()
            is_folder = stat.S_ISDIR(info.st_mode)
            if target.is_symlink() or (not is_folder and not stat.S_ISREG(info.st_mode)):
                raise ValueError
            if is_folder and has_mount(target):
                raise ArchiveError(409, "다른 저장소가 연결된 폴더는 휴지통으로 옮길 수 없습니다.")
            item_id = secrets.token_hex(16)
            folder = self.root / item_id
            mkdir(folder, 0o700)
            now = self.now()
            data = {"path": "/".join(parts), "name": name, "size": None if is_folder else info.st_size, "folder": is_folder,
                    "deleted": now, "expires": now + RETENTION}
            try:
                with (folder / "item.json").open("x", encoding="utf-8") as meta:
                    json.dump(data, meta, ensure_ascii=False)
                    meta.flush()
                    os.fsync(meta.fileno())
                publish_folder(parent, name, folder, "file")
            except BaseException:
                if not (folder / "file").exists():
                    shutil.rmtree(folder)
                raise
            self.drive.unindex(data["path"])

    def restore(self, item_id, split_path):
        if not re.fullmatch(r"[a-f0-9]{32}", item_id):
            raise ValueError
        with self.lock, self.drive.index_lock:
            item = next((data for data in self.entries(self.now()) if data["id"] == item_id), None)
            if not item:
                raise FileNotFoundError
            parts = split_path(item["path"])
            with self.drive.directory(parts[:-1]) as parent:
                store = self.root / item_id
                publish_folder(store, "file", parent, parts[-1])
                info = (parent / parts[-1]).lstat()
            shutil.rmtree(self.root / item_id)
            self.drive.record_restored(parts, info)
