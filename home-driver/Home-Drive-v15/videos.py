"""Prepare browser-compatible copies of videos without modifying originals."""
import contextlib
import json
import os
import shutil
import tempfile
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from fsops import HAS_PROC_FD
from renderers import ViewerError, command

FORMATS = {
    ".mp4": "mov", ".mov": "mov", ".m4v": "mov", ".3gp": "mov", ".3g2": "mov",
    ".avi": "avi", ".mkv": "matroska", ".webm": "matroska", ".wmv": "asf",
    ".asf": "asf", ".flv": "flv", ".mpeg": "mpeg", ".mpg": "mpeg", ".vob": "mpeg",
    ".ts": "mpegts", ".m2ts": "mpegts", ".mts": "mpegts", ".ogv": "ogg",
}
MAX_OUTPUT = 1024 ** 3
MAX_CACHE = 2 * MAX_OUTPUT
MAX_PENDING = 4
MAX_ENTRIES = 64


@dataclass
class Video:
    status: str = "preparing"
    path: Path | None = None
    size: int = 0
    error: ViewerError | None = None


class VideoPreviews:
    def __init__(self):
        self.entries = OrderedDict()
        self.lock = threading.Lock()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="video-preview")
        self.cache = None
        self.pending = 0
        self.size = 0

    def prepare(self, stream, extension):
        if extension not in FORMATS:
            raise ViewerError(415, "동영상 미리보기를 지원하는 형식이 아닙니다.")
        info = os.fstat(stream.fileno())
        key = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns, extension)
        video = self.entries.get(key)
        if video is None:
            if self.pending >= MAX_PENDING:
                raise ViewerError(503, "동영상 변환 대기열이 가득 찼습니다. 잠시 후 다시 열어 주세요.")
            if not shutil.which("ffprobe") or not shutil.which("ffmpeg"):
                raise ViewerError(503, "동영상 미리보기를 사용하려면 서버에 FFmpeg와 ffprobe를 설치해 주세요.")
            if self.cache is None:
                self.cache = tempfile.TemporaryDirectory(prefix="home-drive-videos-")
            self.evict()
            video = Video()
            descriptor = os.dup(stream.fileno())
            self.entries[key] = video
            self.pending += 1
            self.worker.submit(self.convert, descriptor, extension, video)
        self.entries.move_to_end(key)
        if video.error:
            raise video.error
        return video

    def status(self, stream, extension):
        with self.lock:
            return self.prepare(stream, extension).status

    @contextlib.contextmanager
    def open(self, stream, extension):
        with self.lock:
            video = self.prepare(stream, extension)
            if video.status == "preparing":
                raise ViewerError(409, "동영상 미리보기를 준비하고 있습니다.")
            cached = video.path.open("rb") if video.path else None
            size = video.size
        if cached:
            with cached:
                yield cached, size
        else:
            yield stream, size

    def evict(self, incoming=0):
        for key, entry in list(self.entries.items()):
            if len(self.entries) < MAX_ENTRIES and self.size + incoming <= MAX_CACHE:
                break
            if entry.status == "preparing":
                continue
            if entry.path:
                entry.path.unlink(missing_ok=True)
                self.size -= entry.size
            del self.entries[key]

    def convert(self, descriptor, extension, entry):
        original_size = os.fstat(descriptor).st_size
        input_options = ["-protocol_whitelist", "file,pipe", "-f", FORMATS[extension]]
        output = None
        source = None
        cleanup = None
        descriptors = ()
        try:
            if HAS_PROC_FD:
                source = f"/proc/self/fd/{descriptor}"
                descriptors = (descriptor,)
            else:
                handle = tempfile.NamedTemporaryFile(dir=self.cache.name, suffix=extension, delete=False)
                cleanup = Path(handle.name)
                with os.fdopen(os.dup(descriptor), "rb") as stream:
                    shutil.copyfileobj(stream, handle, 1024 * 1024)
                handle.close()
                source = str(cleanup)
            report = command(["ffprobe", "-v", "error", *input_options, "-show_entries",
                              "stream=index,codec_type,codec_name,pix_fmt:stream_disposition=attached_pic:format_tags=major_brand",
                              "-of", "json", source], timeout=15, descriptors=descriptors)
            info = json.loads(report)
            streams = info.get("streams", [])
            movie = next((item for item in streams if item["codec_type"] == "video"
                          and not item.get("disposition", {}).get("attached_pic")), None)
            if movie is None:
                raise ViewerError(422, "재생할 영상 트랙을 찾을 수 없습니다.")
            audio = [item for item in streams if item["codec_type"] == "audio"]
            brand = info.get("format", {}).get("tags", {}).get("major_brand", "").strip()
            first_video = next(item for item in streams if item["codec_type"] == "video")
            compatible = (extension in {".mp4", ".m4v"} and brand and brand != "qt"
                          and first_video == movie and movie.get("codec_name") == "h264"
                          and movie.get("pix_fmt") == "yuv420p"
                          and all(item.get("codec_name") == "aac" for item in audio))
            if not compatible:
                with tempfile.NamedTemporaryFile(dir=self.cache.name, suffix=".mp4", delete=False) as handle:
                    output = Path(handle.name)
                command(["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-y", *input_options,
                         "-threads", "2", "-i", source, "-map", f"0:{movie['index']}", "-map", "0:a:0?",
                         "-map_metadata", "-1", "-map_chapters", "-1", "-filter_threads", "2",
                         "-vf", "scale=w='min(1280,iw)':h='min(720,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
                         "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                         "-crf", "23", "-maxrate", "3M", "-bufsize", "6M",
                         "-c:a", "aac", "-ac", "2", "-b:a", "128k", "-movflags", "+faststart",
                         "-fs", str(MAX_OUTPUT), str(output)], timeout=1800, descriptors=descriptors)
                if output.stat().st_size >= MAX_OUTPUT - 1024 ** 2:
                    raise ViewerError(413, "재생용 동영상이 1 GiB 한도를 넘었습니다. 원본을 다운로드해 재생해 주세요.")
            with self.lock:
                if output:
                    result_size = output.stat().st_size
                    self.evict(result_size)
                    entry.path = output
                    self.size += result_size
                    entry.size = result_size
                    output = None
                else:
                    entry.size = original_size
                entry.status = "ready"
        except Exception as exc:
            with self.lock:
                entry.error = (exc if isinstance(exc, ViewerError) else
                               ViewerError(422, "동영상을 변환하지 못했습니다. 원본을 다운로드해 재생해 주세요."))
                entry.status = "failed"
        finally:
            os.close(descriptor)
            if cleanup:
                cleanup.unlink(missing_ok=True)
            if output:
                output.unlink(missing_ok=True)
            with self.lock:
                self.pending -= 1