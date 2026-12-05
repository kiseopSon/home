"""Validate ZIP paths and unpack into a private staging directory."""
import stat
import struct
import zipfile
import zlib

from fsops import disk_free, mkdir, publish_folder as move_entry

MAX_ENTRIES = 10_000
MAX_DIRECTORY_BYTES = 16 * 1024 ** 2
MAX_DEPTH = 48
BLOCK = 1024 * 1024


class ArchiveError(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def member_name(info):
    name = info.orig_filename
    if not info.flag_bits & 0x800:
        raw = name.encode("cp437")
        for encoding in ("utf-8", "cp949"):
            try:
                converted = raw.decode(encoding)
            except UnicodeDecodeError:
                continue
            if encoding == "utf-8" or any("가" <= char <= "힣" for char in converted):
                name = converted
                break
    return name.replace("\\", "/")


def inspect_archive(archive, validate_path, limit):
    explicit = set()
    paths = {}
    entries = []
    size = 0
    for info in archive.infolist():
        name = member_name(info)
        is_dir = name.endswith("/")
        while name.startswith("./"):
            name = name[2:]
        if not name and is_dir:
            continue
        mode = stat.S_IFMT(info.external_attr >> 16) if info.create_system == 3 else 0
        if info.flag_bits & 1:
            raise ArchiveError(422, "암호가 걸린 ZIP은 풀 수 없습니다. ZIP 그대로 저장해 주세요.")
        if mode not in (0, stat.S_IFDIR if is_dir else stat.S_IFREG) or info.external_attr & 0x400:
            raise ArchiveError(422, "ZIP 안에 링크 또는 특수 파일이 있습니다.")
        if len(explicit) >= MAX_ENTRIES:
            raise ArchiveError(413, "ZIP 안의 파일과 폴더는 최대 10,000개까지 풀 수 있습니다.")
        if ":" in name or not name or len(name.encode("utf-8")) > 3800:
            raise ArchiveError(422, "ZIP 안에 사용할 수 없는 경로가 있습니다.")
        parts = tuple(validate_path(name.removesuffix("/")))
        if not parts or len(parts) > MAX_DEPTH or parts in explicit:
            raise ArchiveError(422, "ZIP 안에 비어 있거나 중복되거나 너무 깊은 경로가 있습니다.")
        explicit.add(parts)
        for length in range(1, len(parts) + 1):
            branch = parts[:length]
            folder = length < len(parts) or is_dir
            if paths.setdefault(branch, folder) != folder:
                raise ArchiveError(422, "ZIP 안에서 같은 경로를 파일과 폴더로 사용합니다.")
            if len(paths) > MAX_ENTRIES:
                raise ArchiveError(413, "ZIP 안의 파일과 폴더는 최대 10,000개까지 풀 수 있습니다.")
        if not is_dir:
            size += info.file_size
            if size > limit:
                raise ArchiveError(413, "압축을 푼 전체 크기가 서버의 파일 업로드 한도를 초과합니다.")
        entries.append((info, parts, is_dir))
    return entries, size


def extract_zip(stream, destination, validate_path, limit):
    try:
        # CPython's reader handles both regular and ZIP64 end records. Check the
        # bounds before ZipFile allocates memory for the central directory.
        record = zipfile._EndRecData(stream)
        if not record:
            raise zipfile.BadZipFile
        if record[zipfile._ECD_ENTRIES_TOTAL] > MAX_ENTRIES or record[zipfile._ECD_SIZE] > MAX_DIRECTORY_BYTES:
            raise ArchiveError(413, "ZIP의 파일 목록이 압축 해제 한도를 초과합니다.")
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            entries, size = inspect_archive(archive, validate_path, limit)
            if size > disk_free(destination):
                raise ArchiveError(507, "압축을 풀 저장 공간이 부족합니다.")
            for info, parts, is_dir in entries:
                target = destination.joinpath(*parts)
                if is_dir:
                    mkdir(target, 0o750, parents=True, exist_ok=True)
                    continue
                mkdir(target.parent, 0o750, parents=True, exist_ok=True)
                with archive.open(info) as packed, target.open("xb") as output:
                    while block := packed.read(BLOCK):
                        output.write(block)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, UnicodeError, EOFError, struct.error, zlib.error) as exc:
        raise ArchiveError(422, "ZIP이 손상되었거나 지원하지 않는 압축 방식입니다.") from exc


def publish_folder(source_dir, source_name, target_dir, target_name):
    # Linux prefers renameat2(RENAME_NOREPLACE). Other platforms fall back to
    # existence check + rename within the same storage volume.
    try:
        move_entry(source_dir, source_name, target_dir, target_name)
    except FileExistsError:
        raise
    except FileNotFoundError:
        raise
    except OSError as exc:
        raise ArchiveError(501, "이 저장소에서는 항목을 안전하게 게시할 수 없습니다.") from exc
