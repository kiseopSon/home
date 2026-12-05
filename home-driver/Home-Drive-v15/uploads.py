"""Disk-backed uploads isolated until a local administrator publishes them."""
import contextlib
import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
import unicodedata

from archives import extract_zip, publish_folder
from fsops import mkdir

UPLOADS_NAME = ".homedrive-pending"
ID = re.compile(r"[a-f0-9]{32}")


class PendingUploads:
    def __init__(self, drive, validate_path):
        self.drive = drive
        self.validate_path = validate_path
        self.lock = threading.Lock()
        self.root = drive.root / UPLOADS_NAME
        mkdir(self.root, 0o700, exist_ok=True)

    def stage(self, owner, parent, name, size, mode, receive):
        key = secrets.token_hex(16)
        stage = self.root / (".upload-" + key)
        mkdir(stage, 0o700)
        try:
            with (stage / "file").open("xb") as stream:
                receive(stream, size)
            data = {"pendingId": key, "owner": owner, "parent": parent, "name": name,
                    "path": f"{parent}/{name}" if parent else name, "size": size,
                    "modified": int(time.time()), "folder": False, "mode": mode}
            with (stage / "item.json").open("x", encoding="utf-8") as metadata:
                json.dump(data, metadata, ensure_ascii=False)
                metadata.flush()
                os.fsync(metadata.fileno())
            publish_folder(self.root, stage.name, self.root, key)
        finally:
            if stage.exists():
                shutil.rmtree(stage)
        return key

    def read(self, key):
        if not ID.fullmatch(key):
            raise FileNotFoundError
        entry = self.root / key
        if not (entry / "file").is_file():
            raise FileNotFoundError
        return json.loads((entry / "item.json").read_text(encoding="utf-8"))

    @staticmethod
    def visible(data):
        return {k: v for k, v in data.items() if k != "owner"}

    def list(self, owner=None, parent="", query=""):
        if owner == "":
            return []
        items = []
        key = unicodedata.normalize("NFC", query).casefold()
        for entry in self.root.iterdir():
            try:
                data = self.read(entry.name)
            except FileNotFoundError:
                continue
            if owner is not None:
                if data["owner"] != owner:
                    continue
                if key:
                    if key not in unicodedata.normalize("NFC", data["path"]).casefold():
                        continue
                elif data["parent"] != parent:
                    continue
            items.append(self.visible(data))
        return sorted(items, key=lambda item: (item["modified"], item["pendingId"]), reverse=True)

    @contextlib.contextmanager
    def open(self, key, *, owner=None, path=None):
        data = self.read(key)
        if owner is not None and (data["owner"] != owner or data["path"] != path):
            raise FileNotFoundError
        with (self.root / key / "file").open("rb") as stream:
            yield stream, os.fstat(stream.fileno()).st_size, data["name"]

    def approve(self, key):
        with self.lock:
            data = self.read(key)
            parts = self.validate_path(data["parent"])
            entry = self.root / key
            name = data["name"]
            original = "file"
            if data["mode"] == "extract":
                original = "expanded"
                name = name[:-4]
                output = entry / original
                if output.exists():
                    shutil.rmtree(output)
                mkdir(output, 0o750)
                try:
                    with (entry / "file").open("rb") as stream:
                        extract_zip(stream, output, self.validate_path, self.drive.upload_limit)
                    self.publish(entry, original, parts, name)
                finally:
                    if output.exists():
                        shutil.rmtree(output)
            else:
                self.publish(entry, original, parts, name)
            shutil.rmtree(entry)
            return name

    def publish(self, entry, original, parts, name):
        with self.drive.index_lock, self.drive.directory(parts) as destination:
            publish_folder(entry, original, destination, name)
            if original != "file":
                (entry / "file").unlink(missing_ok=True)
            try:
                info = (destination / name).lstat()
                self.drive.record_restored([*parts, name], info)
            except Exception:
                logging.exception("Approved upload could not be indexed")
                self.drive.scan_requested.set()
