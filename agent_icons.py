"""Read the first Windows icon group without running the source executable."""
import hashlib
from pathlib import Path
import struct
import tempfile

FILES = ("GPT.ico", "Antigravity.ico", "Claude.ico", "ZCode.ico", "Kimi.ico", "Hermes.ico", "Grok.ico")
HERMES = FILES[5]


def extract(exe):
    import win32api
    import win32con
    lib = win32api.LoadLibraryEx(str(exe), 0, win32con.LOAD_LIBRARY_AS_DATAFILE)
    try:
        group_id = win32api.EnumResourceNames(lib, 14)[0]
        group = win32api.LoadResource(lib, 14, group_id)
        reserved, kind, count = struct.unpack_from("<HHH", group)
        if reserved or kind != 1 or not count or len(group) < 6 + 14 * count:
            raise ValueError("Invalid icon directory")
        directory = bytearray(group[:6])
        images = bytearray()
        for pos in range(6, 6 + 14 * count, 14):
            resource = struct.unpack_from("<H", group, pos + 12)[0]
            data = win32api.LoadResource(lib, 3, resource)
            directory.extend(group[pos:pos+8])
            directory.extend(struct.pack("<II", len(data), 6 + count * 16 + len(images)))
            images.extend(data)
        return bytes(directory + images)
    finally:
        win32api.FreeLibrary(lib)


def save_missing(target, data, validate, stock_hermes=False):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".ico", delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(data)
        if not validate(tmp):
            return
        if stock_hermes:
            target.with_suffix(".stock.sha256").write_text(hashlib.sha256(data).hexdigest(), "ascii")
        tmp.rename(target)  # Windows refuses to overwrite a concurrent user replacement.
    finally:
        tmp.unlink(missing_ok=True)


def custom_hermes(folder, validate):
    target = folder / "icons" / HERMES
    if validate(target):
        marker = target.with_suffix(".stock.sha256")
        if marker.is_file() and marker.read_bytes() == hashlib.sha256(target.read_bytes()).hexdigest().encode():
            return None
        return target
    legacy = folder / HERMES
    return legacy if validate(legacy) else None
