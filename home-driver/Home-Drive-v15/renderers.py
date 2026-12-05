"""Convert Office, PDF and Markdown into browser-friendly previews."""
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
from collections import OrderedDict
from pathlib import Path

from fsops import HAS_PROC_FD, mkdir

WORD = {".doc", ".docx", ".docm", ".dot", ".dotx", ".dotm", ".rtf", ".odt"}
SHEETS = {".xls", ".xlsx", ".xlsm", ".xlsb", ".xlt", ".xltx", ".xltm", ".ods"}
SLIDES = {".ppt", ".pptx", ".pptm", ".pps", ".ppsx", ".ppsm", ".pot", ".potx", ".potm", ".odp"}
OFFICE = WORD | SHEETS | SLIDES
MARKDOWN = {".md", ".markdown"}
MAX_OFFICE_BYTES = 32 * 1024 * 1024
MAX_CACHE_BYTES = 64 * 1024 * 1024
MAX_MARKDOWN_BYTES = 8 * 1024 * 1024
PDF_FONTS = Path(__file__).resolve().parent / "deploy" / "pdf-fonts.conf"


class ViewerError(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def command(args, *, fallback=None, timeout=30, data=None, descriptors=()):
    executable = shutil.which(args[0]) or (shutil.which(fallback) if fallback else None)
    if not executable:
        raise ViewerError(503, f"서버에 {args[0]} 미리보기 도구가 설치되어 있지 않습니다.")
    env = {**os.environ, "LC_ALL": "C"}
    if PDF_FONTS.is_file() and args[0] in {"pdftoppm", "pdfinfo"}:
        env["FONTCONFIG_FILE"] = str(PDF_FONTS)
    popen_args = {
        "stdin": subprocess.PIPE if data is not None else subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "env": env,
    }
    if os.name == "nt":
        popen_args["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        popen_args["start_new_session"] = True
        if descriptors:
            popen_args["pass_fds"] = descriptors
    with subprocess.Popen([executable, *args[1:]], **popen_args) as process:
        try:
            output, _ = process.communicate(data, timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                if os.name == "nt":
                    process.kill()
                else:
                    os.killpg(process.pid, signal.SIGKILL)
            except (ProcessLookupError, OSError):
                pass
            process.communicate()
            raise ViewerError(504, "미리보기 변환 시간이 초과되었습니다. 원본은 다운로드할 수 있습니다.") from None
        if process.returncode:
            raise ViewerError(422, "문서를 읽을 수 없습니다. 파일 손상 여부나 암호 설정을 확인하세요.")
        return output


class Documents:
    def __init__(self):
        self.lock = threading.Lock()
        self.office_cache = OrderedDict()
        self.cache_size = 0

    def pdf_source(self, stream, size, extension):
        if extension == ".pdf":
            if b"%PDF-" not in stream.read(1024):
                raise ViewerError(415, "PDF 형식으로 읽을 수 없는 파일입니다.")
            stream.seek(0)
            if HAS_PROC_FD:
                fd = stream.fileno()
                return f"/proc/self/fd/{fd}", None, (fd,), None
            handle = tempfile.NamedTemporaryFile(prefix="home-drive-pdf-", suffix=".pdf", delete=False)
            try:
                shutil.copyfileobj(stream, handle, 1024 * 1024)
                handle.close()
                stream.seek(0)
                return handle.name, None, (), handle.name
            except Exception:
                handle.close()
                Path(handle.name).unlink(missing_ok=True)
                raise
        if extension not in OFFICE:
            raise ViewerError(415, "페이지로 표시할 수 없는 형식입니다.")
        if size > MAX_OFFICE_BYTES:
            raise ViewerError(413, "32 MiB를 넘는 Office 문서는 다운로드해 열어 주세요.")
        info = os.fstat(stream.fileno())
        key = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns, extension)
        with self.lock:
            pdf = self.office_cache.get(key)
            if pdf is not None:
                self.office_cache.move_to_end(key)
            else:
                pdf = self.convert_office(stream, extension)
                while self.office_cache and (self.cache_size + len(pdf) > MAX_CACHE_BYTES or len(self.office_cache) >= 16):
                    _, old = self.office_cache.popitem(last=False)
                    self.cache_size -= len(old)
                self.office_cache[key] = pdf
                self.cache_size += len(pdf)
        return "-", pdf, (), None

    @staticmethod
    def convert_office(stream, extension):
        with tempfile.TemporaryDirectory(prefix="home-drive-office-") as directory:
            work = Path(directory)
            source = work / ("document" + extension)
            profile = work / "profile"
            mkdir(profile / "user", parents=True)
            (profile / "user" / "registrymodifications.xcu").write_text(
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
                '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
                '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
                '<prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop>'
                '</item></oor:items>', encoding="utf-8")
            with source.open("wb") as output:
                shutil.copyfileobj(stream, output, 1024 * 1024)
            # Single-page export keeps all cells on each sheet, independent of print area.
            export = 'pdf:calc_pdf_Export:{"SinglePageSheets":{"type":"boolean","value":"true"}}' if extension in SHEETS else "pdf"
            command(["libreoffice", f"-env:UserInstallation={profile.as_uri()}", "--headless", "--nologo",
                     "--nodefault", "--norestore", "--convert-to", export, "--outdir", directory, str(source)],
                    fallback="soffice", timeout=60)
            output = work / "document.pdf"
            if not output.is_file():
                raise ViewerError(422, "Office 문서를 변환할 수 없습니다. 파일 형식이나 암호 설정을 확인하세요.")
            if output.stat().st_size > MAX_CACHE_BYTES:
                raise ViewerError(413, "변환된 문서가 너무 큽니다. 원본을 다운로드해 열어 주세요.")
            return output.read_bytes()

    def count(self, stream, size, extension):
        source, data, descriptors, cleanup = self.pdf_source(stream, size, extension)
        try:
            summary = command(["pdfinfo", source], data=data, descriptors=descriptors)
            match = re.search(rb"^Pages:\s+(\d+)", summary, re.M)
            if not match or int(match[1]) < 1:
                raise ViewerError(422, "문서에서 표시할 페이지를 찾을 수 없습니다.")
            return int(match[1])
        finally:
            if cleanup:
                Path(cleanup).unlink(missing_ok=True)

    def page(self, stream, size, extension, page):
        source, data, descriptors, cleanup = self.pdf_source(stream, size, extension)
        try:
            payload = command(["pdftoppm", "-f", str(page), "-l", str(page), "-singlefile", "-scale-to", "2000",
                               "-png", source], data=data, descriptors=descriptors)
            if not payload.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ViewerError(404, "문서에 해당 페이지가 없습니다.")
            return payload
        finally:
            if cleanup:
                Path(cleanup).unlink(missing_ok=True)


def markdown_html(stream, size, decoder):
    if size > MAX_MARKDOWN_BYTES:
        raise ViewerError(413, "8 MiB를 넘는 Markdown은 다운로드해 열어 주세요.")
    data = decoder(stream.read(MAX_MARKDOWN_BYTES + 1)).encode()
    return command(["pandoc", "--sandbox", "--from=markdown-raw_html+pipe_tables+task_lists",
                    "--to=html5", "--highlight-style=pygments"], data=data)
