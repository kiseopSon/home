"""Read a bounded text preview without opening a native Office application."""
import re
import xml.etree.ElementTree as ET
import zipfile

TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".tsv", ".log", ".json"}
OFFICE_EXTENSIONS = {".docx", ".hwpx", ".odt"}
MAX_TEXT_BYTES = 256 * 1024
MAX_ARCHIVE_BYTES = 16 * 1024 * 1024
MAX_XML_BYTES = 4 * 1024 * 1024
OFFICE_PARAGRAPHS = {
    ".docx": {"{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"},
    ".hwpx": {"{http://www.hancom.co.kr/hwpml/2011/paragraph}p"},
    ".odt": {"{urn:oasis:names:tc:opendocument:xmlns:text:1.0}p", "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}h"},
}


def decode_text(payload):
    encodings = ("utf-16",) if payload.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig", "cp949")
    for encoding in encodings:
        try:
            return payload.decode(encoding)
        except UnicodeDecodeError:
            continue
    return payload.decode("utf-8", errors="replace")


def document_text(stream, size, extension):
    if extension in TEXT_EXTENSIONS:
        data = stream.read(MAX_TEXT_BYTES + 1)
        text = decode_text(data[:MAX_TEXT_BYTES])
        if "\x00" in text:
            raise ValueError("텍스트 형식으로 읽을 수 없는 파일입니다.")
        return text, len(data) > MAX_TEXT_BYTES
    if size > MAX_ARCHIVE_BYTES:
        raise ValueError("16 MiB를 넘는 문서는 다운로드해 열어 주세요.")
    try:
        with zipfile.ZipFile(stream) as archive:
            return office_text(archive, extension)
    except (zipfile.BadZipFile, ET.ParseError, UnicodeError, KeyError, RuntimeError, NotImplementedError):
        raise ValueError("문서가 손상되었거나 미리보기에서 읽을 수 없는 형식입니다.") from None


def office_text(archive, extension):
    if extension == ".hwpx":
        sections = [name for name in archive.namelist() if re.fullmatch(r"Contents/section[0-9]+\.xml", name)]
        sections.sort(key=lambda name: int(name.removeprefix("Contents/section").removesuffix(".xml")))
        if not sections:
            raise KeyError("Contents/section")
    else:
        sections = ["word/document.xml" if extension == ".docx" else "content.xml"]
    remaining_xml = MAX_XML_BYTES
    remaining_text = MAX_TEXT_BYTES
    paragraphs = []
    for section in sections:
        info = archive.getinfo(section)
        if info.file_size > remaining_xml:
            return "\n".join(paragraphs), True
        with archive.open(info) as xml:
            data = xml.read(remaining_xml + 1)
        if len(data) > remaining_xml:
            return "\n".join(paragraphs), True
        remaining_xml -= len(data)
        encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        content = data.decode(encoding)
        if "<!DOCTYPE" in content:
            raise ValueError("문서에 미리보기에서 허용되지 않는 XML 선언이 있습니다.")
        root = ET.fromstring(content)
        for element in root.iter():
            if element.tag not in OFFICE_PARAGRAPHS[extension]:
                continue
            if extension == ".odt":
                line = "".join(element.itertext())
            else:
                line = "".join(child.text or "" for child in element.iter() if child.tag.rsplit("}", 1)[-1] == "t")
            if len(line) + 1 > remaining_text:
                paragraphs.append(line[:remaining_text])
                return "\n".join(paragraphs), True
            paragraphs.append(line)
            remaining_text -= len(line) + 1
    return "\n".join(paragraphs), False


IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".jpe": "image/jpeg",
    ".png": "image/png",
    ".apng": "image/apng",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".avif": "image/avif",
    ".ico": "image/x-icon",
}


def image_mime(stream, suffix):
    """Identify a supported raster encoding before serving it inline."""
    mime = IMAGE_TYPES.get(suffix)
    if not mime:
        return None
    header = stream.read(256)
    stream.seek(0)
    if suffix in {".png", ".apng"}:
        matches = header.startswith(b"\x89PNG\r\n\x1a\n")
    elif suffix in {".jpg", ".jpeg", ".jpe"}:
        matches = header.startswith(b"\xff\xd8\xff")
    elif suffix == ".gif":
        matches = header.startswith((b"GIF87a", b"GIF89a"))
    elif suffix == ".webp":
        matches = header.startswith(b"RIFF") and header[8:12] == b"WEBP"
    elif suffix == ".bmp":
        matches = header.startswith(b"BM")
    elif suffix == ".ico":
        matches = header.startswith(b"\x00\x00\x01\x00")
    else:  # AVIF is identified by the major or compatible brand in the ftyp box.
        box_size = min(int.from_bytes(header[:4], "big"), len(header))
        brands = [header[8:12], *(header[i:i+4] for i in range(16, box_size, 4))]
        matches = header[4:8] == b"ftyp" and any(brand in {b"avif", b"avis"} for brand in brands)
    return mime if matches else None
