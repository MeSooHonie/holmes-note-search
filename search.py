"""Holmes Note Search. Find a literal phrase in local UTF-8 notes."""

import argparse
import os
from pathlib import Path
import stat
import sys
import unicodedata

MAX_FILE = 1024 * 1024
MAX_TOTAL = 64 * MAX_FILE
MAX_DEPTH = 8
MAX_ENTRIES = 10_000
SKIP_DIRS = {
    "$recycle.bin", "system volume information", "windows", "windows.old",
    "program files", "program files (x86)", "programdata", "appdata",
    "dev", "etc", "proc", "sys", "boot", "node_modules", "__pycache__", "venv",
}
PRIVATE_WORDS = ("password", "credential", "secret", "private_key", "apikey",
                 "api_key", "access_token", "recovery_code", "passphrase")


def excluded(path, info):
    """Do not descend through links, junctions, or hidden/system entries."""
    attrs = getattr(info, "st_file_attributes", 0)
    masks = (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM |
             stat.FILE_ATTRIBUTE_REPARSE_POINT)
    return (path.name.startswith(".") or stat.S_ISLNK(info.st_mode)
            or bool(attrs & masks)
            or (stat.S_ISDIR(info.st_mode) and path.name.casefold() in SKIP_DIRS))


def chosen_folder(raw):
    path = Path(raw)
    if not raw.strip() or ".." in path.parts or raw.startswith(("//", "\\\\")):
        raise ValueError
    if os.name == "nt" and (":" in str(path)[2:] or (path.drive and not path.root)):
        raise ValueError
    path = path.absolute()
    if not path.name or path.drive.startswith("\\\\"):
        raise ValueError
    for part in (*reversed(path.parents), path):
        if part.name:
            info = part.lstat()
            if excluded(part, info) or not stat.S_ISDIR(info.st_mode):
                raise ValueError
    return path


def clean(text):
    """Neutralize terminal escape sequences and invisible formatting controls."""
    return "".join(c if c.isprintable() else " " for c in text)


def snippet(line, offset, length):
    # The match position refers to the case-folded text. Map back to original
    # characters, since case folding can expand a letter such as German sharp S.
    before = 0
    for i, ch in enumerate(line):
        before += len(ch.casefold())
        if before > offset:
            break
    start = max(0, i - 42)
    end = i + length + 56
    return ("…" if start else "") + clean(line[start:end]).strip() + (
        "…" if end < len(line) else "")


def note_file(path):
    name = path.name.casefold().replace("-", "_").replace(" ", "_")
    return (path.suffix.casefold() in {".md", ".txt"}
            and not any(word in name for word in PRIVATE_WORDS))


def read_note(path, budget):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > min(MAX_FILE, budget):
            return b""
        return stream.read(min(MAX_FILE, budget))


def scan(root, query, limit):
    needle = unicodedata.normalize("NFC", query).casefold()
    pending = [(root, 0)]
    entries = hits = skipped = 0
    remaining = MAX_TOTAL
    while pending:
        folder, depth = pending.pop()
        try:
            children = []
            with os.scandir(folder) as items:
                for item in items:
                    if entries >= MAX_ENTRIES:
                        print("Entry limit reached. Choose a smaller folder.", file=sys.stderr)
                        return 2
                    entries += 1
                    children.append(Path(item.path))
        except OSError:
            skipped += 1
            continue
        subfolders = []
        for path in sorted(children, key=lambda p: p.name):
            try:
                info = path.lstat()
                if excluded(path, info):
                    continue
                if stat.S_ISDIR(info.st_mode):
                    if depth < MAX_DEPTH:
                        subfolders.append((path, depth + 1))
                    else:
                        skipped += 1
                    continue
                if not stat.S_ISREG(info.st_mode) or not note_file(path):
                    continue
                if info.st_size > MAX_FILE:
                    skipped += 1
                    continue
                if info.st_size > remaining:
                    print("Read limit reached. Choose a smaller folder.", file=sys.stderr)
                    return 2
                data = read_note(path, remaining)
                remaining -= len(data)
                if b"\x00" in data:
                    skipped += 1
                    continue
                contents = data.decode("utf-8-sig")
            except (OSError, UnicodeError):
                skipped += 1
                continue
            for number, line in enumerate(contents.splitlines(), 1):
                line = unicodedata.normalize("NFC", line)
                offset = line.casefold().find(needle)
                if offset >= 0:
                    name = clean(path.relative_to(root).as_posix())
                    print(f"{name}:{number}  {snippet(line, offset, len(needle))}")
                    hits += 1
                    if hits == limit:
                        print("Result limit reached.", file=sys.stderr)
                        return 0
        pending.extend(reversed(subfolders))
    if skipped:
        print(f"Skipped {skipped} unreadable, binary, oversized or deep entries.",
              file=sys.stderr)
    if not hits:
        print("No matching lines in readable notes.", file=sys.stderr)
    return 0 if hits else (2 if skipped else 1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", help="A local folder containing notes")
    parser.add_argument("phrase", help="Literal text to find on a single line")
    parser.add_argument("--limit", type=int, default=20, help="Maximum results (1–100)")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 100:
        parser.error("Choose a result limit between 1 and 100.")
    if not args.phrase.strip() or len(args.phrase) > 128 or not args.phrase.isprintable():
        parser.error("Use a printable phrase with 1–128 characters.")
    try:
        root = chosen_folder(args.folder)
    except (OSError, ValueError):
        parser.error("Choose a readable local notes folder without links or hidden components.")
    return scan(root, args.phrase, args.limit)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    raise SystemExit(main())
