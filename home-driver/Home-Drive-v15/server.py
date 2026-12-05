import argparse
import base64
import contextlib
import datetime
import errno
import hashlib
import hmac
import html
import ipaddress
import io
import json
import logging
import os
import re
import secrets
import sqlite3
import stat
import threading
import unicodedata
import zipfile
from datetime import timezone
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

from archives import ArchiveError
from fsops import apply_umask, directory as open_directory, mkdir, open_file as open_storage_file, walk as walk_storage
from preview import IMAGE_TYPES, OFFICE_EXTENSIONS, TEXT_EXTENSIONS, decode_text, document_text, image_mime
from uploads import PendingUploads, UPLOADS_NAME
from trash import TRASH_NAME, Trash
from videos import FORMATS as VIDEO_FORMATS, VideoPreviews
from renderers import MARKDOWN, OFFICE, Documents, ViewerError, markdown_html

WEB = Path(__file__).resolve().parent / "web"
STAGING_PREFIX = ".homedrive-upload-"
PAGE_SIZE = 100
BUFFER = 1024 * 1024
ZIP_DOWNLOAD_THRESHOLD = 100_000_000
SPACE_ERRORS = {errno.ENOSPC, getattr(errno, "EDQUOT", None)} - {None}
DENIED = (WEB / "denied.html").read_text(encoding="utf-8")
DENIED_STYLE = DENIED.split("<style>", 1)[1].split("</style>", 1)[0]
DENIED_HASH = base64.b64encode(hashlib.sha256(DENIED_STYLE.encode()).digest()).decode()
COLUMNS = "path, parent, name, folder, size, modified, search_key"
UPSERT = f"""INSERT INTO files ({COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(path) DO UPDATE SET folder=excluded.folder, size=excluded.size,
modified=excluded.modified, search_key=excluded.search_key"""


class RequestError(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


class ZipDownloadBuffer:
    """An unseekable buffer drained between chunks of ZIP output."""

    def __init__(self):
        self.buffer = io.BytesIO()

    def write(self, data):
        return self.buffer.write(data)

    def flush(self):
        pass

    def drain_to(self, destination):
        data = self.buffer.getvalue()
        self.buffer.seek(0)
        self.buffer.truncate(0)
        if data:
            destination.write(data)


def search_key(value):
    return unicodedata.normalize("NFC", value).casefold()


def valid_domain(value):
    return 1 <= len(value) <= 253 and "." in value and all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
        for label in value.split(".")
    )


def canonical_ip(value):
    address = ipaddress.ip_address(value.strip())
    if getattr(address, "scope_id", None):
        raise ValueError("IP zone identifiers are unavailable")
    return str(getattr(address, "ipv4_mapped", None) or address)


WINDOWS_DEVICE = re.compile(r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?$", re.I)


def path_parts(value):
    if not value:
        return []
    parts = value.split("/")
    if any(part in ("", ".", "..", TRASH_NAME, UPLOADS_NAME) or part.startswith(STAGING_PREFIX)
           or "\\" in part or any(ord(char) < 32 or ord(char) == 127 for char in part)
           or len(part.encode("utf-8")) > 255
           or (os.name == "nt" and (WINDOWS_DEVICE.fullmatch(part) or part.endswith((" ", "."))))
           for part in parts):
        raise RequestError(400, "유효한 파일이나 폴더 이름을 입력하세요.")
    return parts


def indexable(name):
    try:
        return bool(path_parts(name))
    except (RequestError, UnicodeError):
        return False


def entry_row(parent, name, info):
    path = f"{parent}/{name}" if parent else name
    folder = int(stat.S_ISDIR(info.st_mode))
    return path, parent, name, folder, None if folder else info.st_size, int(info.st_mtime), search_key(path)


class Drive:
    def __init__(self, config):
        self.root = Path(config["storage_root"]).expanduser().resolve(strict=True)
        state = Path(config["state_directory"]).expanduser().resolve()
        source = Path(__file__).resolve()
        if self.root in (state, *state.parents) or self.root in source.parents:
            raise ValueError("저장소 폴더와 앱 및 상태 경로는 분리해야 합니다.")
        self.domain = config["domain"].lower()
        if not valid_domain(self.domain):
            raise ValueError("domain에 스킴과 포트 없이 호스트 이름만 입력하세요.")
        self.proxy_key = config["proxy_key"]
        if not re.fullmatch(r"[a-fA-F0-9]{64}", self.proxy_key):
            raise ValueError("proxy_key는 64자리 16진수여야 합니다.")
        self.public_port = int(config.get("public_port", 8765))
        self.admin_port = int(config.get("admin_port", 8766))
        self.upload_limit = int(config.get("max_upload_gib", 20)) * 1024 ** 3
        self.scan_seconds = int(config.get("scan_interval_seconds", 300))
        if min(self.upload_limit, self.scan_seconds) <= 0:
            raise ValueError("업로드 한도와 검색 갱신 주기는 양수여야 합니다.")
        if not self.root.is_dir() or self.root.is_symlink():
            raise ValueError("storage_root는 일반 폴더여야 합니다.")
        mkdir(state, 0o700, parents=True, exist_ok=True)
        self.db_path = state / "drive.sqlite3"
        self.index_lock = threading.RLock()
        self.document_slots = threading.BoundedSemaphore(2)
        self.documents = Documents()
        self.videos = VideoPreviews()
        self.pending = None
        self.pending_removals = set()
        self.scan_requested = threading.Event()
        self.scanning = False
        self.scan_error = False
        self.scanned_at = None
        with self.db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS approved (
                    ip TEXT PRIMARY KEY, label TEXT NOT NULL, added_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, parent TEXT NOT NULL,
                    name TEXT NOT NULL, folder INTEGER NOT NULL, size INTEGER, modified INTEGER NOT NULL,
                    search_key TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS folders ON files(parent, folder DESC, name COLLATE NOCASE, path);
                CREATE VIRTUAL TABLE IF NOT EXISTS file_search USING fts5(
                    search_key, content='files', content_rowid='id', tokenize='trigram'
                );
                CREATE TRIGGER IF NOT EXISTS file_added AFTER INSERT ON files BEGIN
                    INSERT INTO file_search(rowid, search_key) VALUES (new.id, new.search_key);
                END;
                CREATE TRIGGER IF NOT EXISTS file_removed AFTER DELETE ON files BEGIN
                    INSERT INTO file_search(file_search, rowid, search_key) VALUES ('delete', old.id, old.search_key);
                END;
                CREATE TRIGGER IF NOT EXISTS file_changed AFTER UPDATE OF search_key ON files
                WHEN new.search_key != old.search_key BEGIN
                    INSERT INTO file_search(file_search, rowid, search_key) VALUES ('delete', old.id, old.search_key);
                    INSERT INTO file_search(rowid, search_key) VALUES (new.id, new.search_key);
                END;
            """)
            row = db.execute("SELECT value FROM settings WHERE key='storage_root'").fetchone()
            if not row or row[0] != str(self.root):
                db.execute("DELETE FROM files")
                db.execute("INSERT OR REPLACE INTO settings VALUES ('storage_root', ?)", (str(self.root),))
        self.trash = Trash(self)
        self.uploads = PendingUploads(self, path_parts)
        threading.Thread(target=self.index_worker, name="drive-index", daemon=True).start()

    @contextlib.contextmanager
    def db(self):
        with contextlib.closing(sqlite3.connect(self.db_path, timeout=15)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    @contextlib.contextmanager
    def directory(self, parts):
        with open_directory(self.root, parts) as folder:
            yield folder

    @contextlib.contextmanager
    def open_file(self, parts):
        try:
            with open_storage_file(self.root, parts) as opened:
                yield opened
        except (FileNotFoundError, NotADirectoryError, OSError) as exc:
            if isinstance(exc, OSError) and getattr(exc, "errno", None) == errno.ELOOP:
                raise RequestError(404, "열 수 있는 파일이 없습니다.") from exc
            if isinstance(exc, (FileNotFoundError, NotADirectoryError)):
                raise RequestError(404, "열 수 있는 파일이 없습니다.") from exc
            raise

    def permitted(self, address):
        with self.db() as db:
            return db.execute("SELECT 1 FROM approved WHERE ip=?", (address,)).fetchone() is not None

    def record(self, row):
        self.record_many((row,))

    def record_many(self, rows):
        with self.index_lock, self.db() as db:
            db.executemany(UPSERT, rows)
            if self.pending is not None:
                self.pending.update((row[0], row) for row in rows)

    def unindex(self, path):
        with self.index_lock, self.db() as db:
            bounds = (path, path + "/", path + "0")
            db.execute("DELETE FROM files WHERE path=? OR (path>=? AND path<?)", bounds)
            if self.pending is not None:
                self.pending_removals.add(bounds)
                for pending_path in list(self.pending):
                    if pending_path == path or pending_path.startswith(path + "/"):
                        del self.pending[pending_path]

    def record_restored(self, parts, info):
        parent = "/".join(parts[:-1])
        rows = [entry_row(parent, parts[-1], info)]
        if stat.S_ISDIR(info.st_mode):
            with self.directory(parts) as folder:
                rows.extend(self.walk(folder, "/".join(parts)))
        self.record_many(rows)

    def index_worker(self):
        while True:
            self.scan_requested.clear()
            self.scanning = True
            try:
                self.scan()
                self.scan_error = False
                self.scanned_at = timestamp()
            except Exception:
                self.scan_error = True
                logging.exception("Index refresh failed")
            finally:
                self.scanning = False
            self.scan_requested.wait(self.scan_seconds)

    def scan(self):
        with self.index_lock:
            self.pending = {}
            self.pending_removals.clear()
        try:
            with self.db() as db:
                db.execute("""CREATE TEMP TABLE observed (
                    path TEXT PRIMARY KEY, parent TEXT, name TEXT, folder INTEGER,
                    size INTEGER, modified INTEGER, search_key TEXT
                )""")
                db.executemany("INSERT INTO observed VALUES (?, ?, ?, ?, ?, ?, ?)", self.walk())
                with self.index_lock:
                    db.executemany("DELETE FROM observed WHERE path=? OR (path>=? AND path<?)", self.pending_removals)
                    db.executemany("INSERT OR REPLACE INTO observed VALUES (?, ?, ?, ?, ?, ?, ?)", self.pending.values())
                    db.execute("DELETE FROM files WHERE path NOT IN (SELECT path FROM observed)")
                    db.execute(f"""INSERT INTO files ({COLUMNS})
                        SELECT {COLUMNS} FROM observed WHERE true
                        ON CONFLICT(path) DO UPDATE SET folder=excluded.folder, size=excluded.size,
                          modified=excluded.modified, search_key=excluded.search_key
                        WHERE files.folder != excluded.folder OR files.size IS NOT excluded.size
                          OR files.modified != excluded.modified OR files.search_key != excluded.search_key
                    """)
                    db.commit()
        finally:
            with self.index_lock:
                self.pending = None
                self.pending_removals.clear()

    def walk(self, start=None, root_path=""):
        for parent, name, info in walk_storage(self.root, start=start, root_path=root_path, indexable=indexable):
            yield entry_row(parent, name, info)

    def results(self, parent, query, offset):
        key = search_key(query)
        fields = "f.path, f.parent, f.name, f.folder, f.size, f.modified"
        limit = (PAGE_SIZE + 1, offset)
        with self.db() as db:
            if len(key) >= 3:
                phrase = '"' + key.replace('"', '""') + '"'
                rows = db.execute(f"""SELECT {fields} FROM file_search JOIN files f ON f.id=file_search.rowid
                    WHERE file_search MATCH ?
                    ORDER BY rank, f.id LIMIT ? OFFSET ?""", (phrase, *limit)).fetchall()
            elif key:
                rows = db.execute(f"""SELECT {fields} FROM files f WHERE instr(search_key, ?) > 0
                    ORDER BY id LIMIT ? OFFSET ?""", (key, *limit)).fetchall()
            else:
                rows = db.execute(f"""SELECT {fields} FROM files f WHERE parent=?
                    ORDER BY folder DESC, name COLLATE NOCASE, path LIMIT ? OFFSET ?""", (parent, *limit)).fetchall()
        return {"items": [dict(row) for row in rows[:PAGE_SIZE]], "more": len(rows) > PAGE_SIZE,
                "scanning": self.scanning, "scanError": self.scan_error, "indexedAt": self.scanned_at}


def timestamp():
    return datetime.datetime.now(timezone.utc).isoformat(timespec="seconds")


class Server(ThreadingHTTPServer):
    request_queue_size = 64

    def __init__(self, drive, admin):
        self.drive = drive
        self.admin = admin
        self.slots = threading.BoundedSemaphore(12 if admin else 48)
        self.host = f"127.0.0.1:{drive.admin_port}" if admin else drive.domain
        super().__init__(("127.0.0.1", drive.admin_port if admin else drive.public_port), Handler)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            request.sendall(b"HTTP/1.0 503 Service Unavailable\r\nContent-Length: 0\r\n\r\n")
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def get_request(self):
        request, address = super().get_request()
        request.settimeout(30)
        return request, address


class Handler(BaseHTTPRequestHandler):
    server_version = "HomeDrive"
    sys_version = ""

    def log_message(self, *_args):
        pass

    def do_GET(self):
        self.dispatch()

    def do_HEAD(self):
        self.dispatch()

    def do_POST(self):
        self.dispatch()

    def response(self, status, content_type, length, *, denied=False, framed=False, **headers):
        self.send_response(status)
        if getattr(self, "upload_cookie", None):
            self.send_header("Set-Cookie", "__Host-HomeDrive-Upload=" + self.upload_cookie +
                             "; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=31536000")
        self.send_header("Content-Type", content_type)
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        styles = f"'sha256-{DENIED_HASH}'" if denied else "'self'"
        ancestors = "'self'" if framed else "'none'"
        if content_type.startswith("text/html") and framed:
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self'; img-src data:; base-uri 'none'; frame-ancestors 'self'; form-action 'none'; sandbox")
        else:
            self.send_header("Content-Security-Policy", f"default-src 'none'; style-src {styles}; script-src 'self'; connect-src 'self'; img-src 'self' data: blob:; media-src 'self'; frame-src 'self'; base-uri 'none'; frame-ancestors {ancestors}; form-action 'self'")
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), str(value))
        self.end_headers()

    def bytes(self, status, kind, body, *, denied=False, framed=False):
        self.response(status, kind, len(body), denied=denied, framed=framed)
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, payload, status=200):
        self.bytes(status, "application/json; charset=utf-8", json.dumps(payload, ensure_ascii=False).encode())

    def denied(self, address):
        body = DENIED.replace("{{ip}}", html.escape(address or "확인 불가")).encode()
        self.bytes(403, "text/html; charset=utf-8", body, denied=True)

    def dispatch(self):
        drive = self.server.drive
        try:
            if self.headers.get_all("Host") != [self.server.host]:
                return self.denied(None)
            on_server = self.server.admin
            if not self.server.admin:
                keys = self.headers.get_all("X-HomeDrive-Key")
                addresses = self.headers.get_all("X-HomeDrive-IP")
                if not keys or len(keys) != 1 or not hmac.compare_digest(keys[0].encode(), drive.proxy_key.encode()):
                    return self.denied(None)
                try:
                    address = canonical_ip(addresses[0]) if addresses and len(addresses) == 1 else None
                except ValueError:
                    address = None
                if not address or not drive.permitted(address):
                    return self.denied(address)
                on_server = ipaddress.ip_address(address).is_loopback

            parsed = urlsplit(self.path)
            route = parsed.path
            admin_path = route == "/admin" or route.startswith("/admin/")
            if admin_path and not on_server:
                raise RequestError(403, "IP 관리는 집 PC에서만 열 수 있습니다.")
            admin_view = self.server.admin or admin_path
            if admin_path:
                route = route.removeprefix("/admin") or "/"
            query = parse_qs(parsed.query, max_num_fields=8)
            self.pending_id = self.param(query, "pending")
            self.upload_owner = self.owner_key()
            if self.command == "POST":
                origin = f"http://{self.server.host}" if self.server.admin else f"https://{self.server.host}"
                if self.headers.get_all("Origin") != [origin] or self.headers.get_all("X-HomeDrive-Action") != ["1"]:
                    raise RequestError(403, "이 위치에서는 작업을 실행할 수 없습니다.")
            if self.command != "POST" and route in ("/", "/style.css", "/app.js", "/admin.js"):
                if route == "/":
                    if not admin_view and self.command == "GET":
                        self.owner_key(create=True)
                    filename = "admin.html" if admin_view else "index.html"
                    kind = "text/html"
                elif route == "/style.css":
                    filename, kind = "style.css", "text/css"
                elif route == ("/admin.js" if admin_view else "/app.js"):
                    filename, kind = route[1:], "text/javascript"
                else:
                    raise RequestError(404, "요청한 페이지가 없습니다.")
                return self.bytes(200, f"{kind}; charset=utf-8", (WEB / filename).read_bytes())

            if admin_view:
                return self.admin_action(route, query)
            parent = self.param(query, "parent")
            parts = path_parts(parent)
            if route == "/api/files" and self.command != "POST":
                term = self.param(query, "q").strip()
                offset = int(self.param(query, "offset") or "0")
                if len(term) > 256 or "\x00" in term or not 0 <= offset <= 10_000_000:
                    raise ValueError
                if not term:
                    with drive.directory(parts):
                        pass
                return self.json({**drive.results(parent, term, offset), "adminAvailable": on_server,
                                  "pendingItems": drive.uploads.list(self.upload_owner, parent, term) if offset == 0 else []})
            if self.command != "POST" and route == "/api/preview/video":
                return self.video(path_parts(self.param(query, "path")))
            if self.command != "POST" and route == "/api/preview/image":
                return self.image(path_parts(self.param(query, "path")), inline=True)
            if self.command != "POST" and route in ("/api/download", "/api/preview", "/api/preview/pdf", "/api/preview/page", "/api/preview/markdown"):
                file_parts = path_parts(self.param(query, "path"))
                if route != "/api/download" and route != "/api/preview/pdf":
                    return self.preview(file_parts, route, self.param(query, "page"))
                return self.download(file_parts, pdf=route == "/api/preview/pdf")
            if route == "/api/upload" and self.command == "POST":
                name = self.param(query, "name")
                mode = self.param(query, "mode")
                return self.upload(parent, parts, name, mode)
            if route == "/api/trash" and self.command != "POST":
                return self.json({"items": drive.trash.list()})
            if route == "/api/trash" and self.command == "POST":
                path = self.read_json().get("path")
                file_parts = path_parts(path) if isinstance(path, str) else []
                if not file_parts:
                    raise ValueError
                drive.trash.move(file_parts)
                return self.json({"moved": True})
            if route == "/api/trash/restore" and self.command == "POST":
                item_id = self.read_json().get("id")
                if not isinstance(item_id, str):
                    raise ValueError
                drive.trash.restore(item_id, path_parts)
                return self.json({"restored": True})
            if route == "/api/folder" and self.command == "POST":
                name = self.read_json().get("name")
                if not isinstance(name, str) or len(path_parts(name)) != 1:
                    raise ValueError
                with drive.index_lock, drive.directory(parts) as folder:
                    path = folder / name
                    mkdir(path, 0o750)
                    drive.record(entry_row(parent, name, path.lstat()))
                return self.json({"created": name}, 201)
            raise RequestError(404, "요청한 페이지가 없습니다.")
        except RequestError as exc:
            self.json({"error": exc.message}, exc.status)
        except (ArchiveError, ViewerError) as exc:
            self.json({"error": str(exc)}, exc.status)
        except (ValueError, OverflowError):
            self.json({"error": "입력값을 확인하세요."}, 400)
        except FileExistsError:
            self.json({"error": "같은 이름이 이미 있습니다."}, 409)
        except (FileNotFoundError, NotADirectoryError):
            self.json({"error": "파일이나 폴더를 찾을 수 없습니다."}, 404)
        except PermissionError:
            self.json({"error": "저장소 폴더의 읽기·쓰기 권한을 확인하세요."}, 403)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENAMETOOLONG):
                self.json({"error": "열 수 없는 파일 경로입니다."}, 404)
            elif exc.errno in SPACE_ERRORS:
                self.json({"error": "디스크 공간이 부족합니다."}, 507)
            else:
                logging.exception("Storage request failed")
                self.json({"error": "저장소에서 작업을 완료하지 못했습니다."}, 500)
        except Exception:
            logging.exception("Request failed")
            self.json({"error": "작업을 완료하지 못했습니다."}, 500)

    @staticmethod
    def param(query, name):
        return query.get(name, [""])[0]

    def length(self, limit):
        values = self.headers.get_all("Content-Length")
        if self.headers.get("Transfer-Encoding") or not values or len(values) != 1 or not re.fullmatch(r"[0-9]{1,18}", values[0]):
            raise RequestError(411, "파일 크기를 확인할 수 없습니다.")
        length = int(values[0])
        if length > limit:
            raise RequestError(413, "허용 용량을 초과했습니다.")
        return length

    def read_json(self):
        value = json.loads(self.rfile.read(self.length(4096)))
        if not isinstance(value, dict):
            raise ValueError
        return value

    def owner_key(self, *, create=False):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get("__Host-HomeDrive-Upload")
        except CookieError:
            cookie = None
        token = cookie.value if cookie and re.fullmatch(r"[a-f0-9]{64}", cookie.value) else ""
        if not token and create:
            token = self.upload_cookie = secrets.token_hex(32)
        return hashlib.sha256(token.encode()).hexdigest() if token else ""

    @contextlib.contextmanager
    def open_visible_file(self, parts):
        drive = self.server.drive
        if self.pending_id:
            with drive.uploads.open(self.pending_id, owner=self.upload_owner, path="/".join(parts)) as (stream, length, _):
                yield stream, length
        else:
            with drive.open_file(parts) as opened:
                yield opened

    def admin_action(self, route, query):
        drive = self.server.drive
        if route == "/api/uploads" and self.command != "POST":
            return self.json({"items": drive.uploads.list()})
        if route == "/api/uploads/file" and self.command != "POST":
            with drive.uploads.open(self.param(query, "id")) as (stream, size, name):
                return self.send_file(stream, size, name, "application/octet-stream", "attachment")
        if route == "/api/uploads/approve" and self.command == "POST":
            key = self.read_json().get("id")
            if not isinstance(key, str):
                raise ValueError
            return self.json({"approved": drive.uploads.approve(key)})
        if route == "/api/access" and self.command != "POST":
            with drive.db() as db:
                rows = db.execute("SELECT * FROM approved ORDER BY added_at DESC, ip").fetchall()
            return self.json({"addresses": [dict(row) for row in rows], "scanning": drive.scanning,
                              "scanError": drive.scan_error, "indexedAt": drive.scanned_at,
                              "uploadGiB": drive.upload_limit // 1024 ** 3, "domain": drive.domain})
        if route == "/api/reindex" and self.command == "POST":
            drive.scan_requested.set()
            return self.json({"queued": True}, 202)
        if route in ("/api/approve", "/api/revoke") and self.command == "POST":
            payload = self.read_json()
            value = payload.get("ip")
            label = payload.get("label", "")
            if not isinstance(value, str) or not isinstance(label, str) or len(label) > 80:
                raise ValueError
            ip = canonical_ip(value)
            with drive.db() as db:
                if route == "/api/approve":
                    db.execute("""INSERT INTO approved VALUES (?, ?, ?)
                        ON CONFLICT(ip) DO UPDATE SET label=excluded.label""", (ip, label, timestamp()))
                else:
                    db.execute("DELETE FROM approved WHERE ip=?", (ip,))
            return self.json({"ip": ip})
        raise RequestError(404, "요청한 페이지가 없습니다.")

    def upload(self, parent, parts, name, mode):
        if len(path_parts(name)) != 1 or mode not in ("", "extract"):
            raise ValueError
        if mode == "extract" and (not name.lower().endswith(".zip") or len(path_parts(name[:-4])) != 1):
            raise RequestError(400, "압축을 풀 ZIP 파일의 이름을 확인해 주세요.")
        drive = self.server.drive
        size = self.length(drive.upload_limit)
        with drive.directory(parts):
            pass
        key = drive.uploads.stage(self.owner_key(create=True), parent, name, size, mode, self.receive_upload)
        return self.json({"pendingId": key, "status": "pending"}, 201)

    def receive_upload(self, stream, size):
        remaining = size
        while remaining:
            block = self.rfile.read(min(remaining, BUFFER))
            if not block:
                raise RequestError(400, "업로드가 중간에 끊겼습니다.")
            stream.write(block)
            remaining -= len(block)
        stream.flush()
        os.fsync(stream.fileno())

    @staticmethod
    def check_pdf(stream, suffix):
        if suffix != ".pdf" or b"%PDF-" not in stream.read(1024):
            raise RequestError(415, "PDF 형식으로 읽을 수 없는 파일입니다.")
        stream.seek(0)

    def preview(self, parts, route, raw_page):
        if not parts:
            raise ValueError
        drive = self.server.drive
        suffix = Path(parts[-1]).suffix.lower()
        if route == "/api/preview" and suffix in IMAGE_TYPES:
            return self.image(parts)
        if route == "/api/preview" and suffix in VIDEO_FORMATS:
            with self.open_visible_file(parts) as (stream, _):
                status = drive.videos.status(stream, suffix)
            return self.json({"kind": "video", "status": status})
        if not drive.document_slots.acquire(blocking=False):
            raise RequestError(503, "문서를 읽는 중입니다. 잠시 후 다시 시도하세요.")
        try:
            with self.open_visible_file(parts) as (stream, size):
                if route == "/api/preview/page":
                    if not re.fullmatch(r"[1-9][0-9]{0,6}", raw_page):
                        raise ValueError
                    picture = drive.documents.page(stream, size, suffix, int(raw_page))
                    return self.bytes(200, "image/png", picture)
                if route == "/api/preview/markdown":
                    if suffix not in MARKDOWN:
                        raise RequestError(415, "Markdown 파일이 아닙니다.")
                    body = markdown_html(stream, size, decode_text)
                    title = html.escape(parts[-1]).encode()
                    document = (b'<!doctype html><html lang="ko"><meta charset="utf-8">'
                                b'<meta name="viewport" content="width=device-width, initial-scale=1">'
                                b"""<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; img-src data:; base-uri 'none'; form-action 'none'">"""
                                b'<link rel="stylesheet" href="/style.css"><title>' + title +
                                b'</title><body class="markdown-page"><article class="markdown-doc">' +
                                body + b'</article></body></html>')
                    return self.bytes(200, "text/html; charset=utf-8", document, framed=True)
                if suffix == ".pdf" or suffix in OFFICE:
                    return self.json({"kind": "pages", "pages": drive.documents.count(stream, size, suffix)})
                if suffix in MARKDOWN:
                    return self.json({"kind": "markdown"})
                if suffix not in TEXT_EXTENSIONS | OFFICE_EXTENSIONS:
                    raise RequestError(415, "이 형식은 다운로드해 열어 주세요.")
                try:
                    text, truncated = document_text(stream, size, suffix)
                except ValueError as error:
                    raise RequestError(422, str(error)) from error
            return self.json({"kind": "text", "text": text, "truncated": truncated,
                              "document": suffix in OFFICE_EXTENSIONS})
        finally:
            drive.document_slots.release()

    def image(self, parts, *, inline=False):
        if not parts:
            raise ValueError
        name = parts[-1]
        with self.open_visible_file(parts) as (stream, size):
            mime = image_mime(stream, Path(name).suffix.lower())
            if not mime:
                raise RequestError(415, "이미지가 손상되었거나 지원하지 않는 형식입니다.")
            if inline:
                return self.send_file(stream, size, name, mime, "inline")
            return self.json({"kind": "image"})

    def video(self, parts):
        if not parts:
            raise ValueError
        drive = self.server.drive
        name = parts[-1]
        with self.open_visible_file(parts) as (source, _):
            with drive.videos.open(source, Path(name).suffix.lower()) as (stream, size):
                self.send_file(stream, size, Path(name).stem + ".mp4", "video/mp4", "inline")

    def download(self, parts, *, pdf=False):
        with self.open_visible_file(parts) as (stream, size):
            name = parts[-1]
            suffix = Path(name).suffix.lower()
            if pdf:
                self.check_pdf(stream, suffix)
            elif size > ZIP_DOWNLOAD_THRESHOLD and suffix != ".zip":
                return self.send_zip_download(stream, size, name)
            mime = "application/pdf" if pdf else "application/octet-stream"
            self.send_file(stream, size, name, mime, "inline" if pdf else "attachment", framed=pdf)

    @staticmethod
    def content_disposition(disposition, name):
        # Older download handlers may only read the ASCII filename parameter.
        fallback = re.sub(r"[^a-zA-Z0-9._ -]", "_", name)
        return f"{disposition}; filename=\"{fallback}\"; filename*=UTF-8''" + quote(name, safe="")

    def send_zip_download(self, stream, size, name):
        self.close_connection = True
        self.response(200, "application/zip", None, Connection="close", Accept_Ranges="none",
                      Content_Disposition=self.content_disposition("attachment", name + ".zip"))
        if self.command == "HEAD":
            return
        output = ZipDownloadBuffer()
        try:
            with zipfile.ZipFile(output, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
                with archive.open(name, mode="w", force_zip64=size >= 2_000_000_000) as member:
                    remaining = size
                    while remaining:
                        block = stream.read(min(remaining, BUFFER))
                        if not block:
                            raise OSError("Source file shrank during download")
                        member.write(block)
                        remaining -= len(block)
                        output.drain_to(self.wfile)
            output.drain_to(self.wfile)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return
        except OSError:
            # Without a central directory a partial response cannot be opened as a complete ZIP.
            logging.exception("ZIP download interrupted")

    def send_file(self, stream, size, name, mime, disposition, *, framed=False):
        start, end, status = 0, size - 1, 200
        headers = {"Content_Disposition": self.content_disposition(disposition, name),
                   "Accept_Ranges": "bytes"}
        range_header = self.headers.get("Range")
        if range_header and not self.headers.get("If-Range"):
            match = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", range_header)
            if match and any(match.groups()):
                first, last = match.groups()
                start = int(first) if first else max(0, size - int(last))
                end = min(end, int(last)) if first and last else end
                if start > end:
                    return self.response(416, mime, 0, framed=framed, Content_Range=f"bytes */{size}")
                status = 206
                headers["Content_Range"] = f"bytes {start}-{end}/{size}"
        remaining = end - start + 1
        self.response(status, mime, remaining, framed=framed, **headers)
        if self.command == "HEAD":
            return
        stream.seek(start)
        while remaining:
            block = stream.read(min(remaining, BUFFER))
            if not block:
                break
            self.wfile.write(block)
            remaining -= len(block)


def main():
    parser = argparse.ArgumentParser(description="Home Drive")
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    args = parser.parse_args()
    apply_umask()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    with args.config.open("rb") as file:
        drive = Drive(tomllib.load(file))
    with Server(drive, False) as public, Server(drive, True) as admin:
        logging.info("Admin http://%s/ · domain https://%s/", admin.host, public.host)
        threading.Thread(target=admin.serve_forever, daemon=True).start()
        try:
            public.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            admin.shutdown()


if __name__ == "__main__":
    main()
