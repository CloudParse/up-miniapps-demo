"""Pack what the build produced into the file the platform stores.

Usage: bundle.py miniapp --version 1.2.3 --out dist-ci     -> dist-ci/miniapp-1.2.3.base64.gz (the index.base64.gz of miniapp.out)
       bundle.py miniapp-url --version 1.2.3 --out dist-ci -> dist-ci/miniapp-1.2.3.zip (every file of miniapp.out, index.html at the root)
       bundle.py plugin  --version 1.2.3 --out dist-ci     -> dist-ci/plugin-1.2.3.mjs (the one ES module the backoffice loads)
       bundle.py widgets --version 1.2.3 --out dist-ci     -> dist-ci/widgets-1.2.3.base64.gz and dist-ci/widgets-1.2.3.json
       bundle.py sdk-version                               -> prints the version of @cloudparse/up-miniapps-sdk the miniapp was built with
Prints the path of the file written. Reads miniapp.yaml of the current directory (the repository root).
The mini-app file is the one `up-sdk build` writes next to dist/index.html: gzip(base64(the single-file HTML)). The shell and the web
launcher read exactly that format, and the platform stores the file as it is (its SHA-256 is the artifact checksum), so it is checked and
copied, never rebuilt.
The URL-mode zip (story 095) holds the files `up-sdk build --mode url` wrote in miniapp.out, with index.html at its root. It is
deterministic: sorted names, a fixed date and fixed permissions, so the same build gives the same bytes. .DS_Store and Thumbs.db are left
out. It refuses a folder that still holds index.base64.gz (an SDK older than 0.26.0 ignores the URL mode and builds a GZ bundle), a link
or a special file in the folder, a zip over MAX_URL_ZIP_BYTES, and a build the organisation API would refuse (URL_* rules: file count,
names, extensions, sizes), before anything is uploaded.
Refuses a symbolic link anywhere on the way, a path that leaves the repository, an output folder inside the sources, a hard link,
a mini-app file that is not a complete gzip of base64 of UTF-8 text (or is over MAX_COMPRESSED_BYTES compressed, MAX_HTML_BYTES decoded),
more than MAX_PLUGIN_BYTES for the plugin module, a widget bundle over MAX_WIDGET_COMPRESSED_BYTES compressed or
MAX_WIDGET_HTML_BYTES decoded, a widget manifest that is not a JSON object of at most MAX_WIDGET_MANIFEST_BYTES, and a target file that is a symbolic link.
"""

import argparse
import base64
import binascii
import json
import os
import re
import shutil
import stat
import sys
import unicodedata
import zipfile
import zlib
from pathlib import Path
from typing import Any

import miniapp_config

MINIAPP_FILE = "index.base64.gz"  # written by `up-sdk build`, read by the shell and the web launcher
MAX_COMPRESSED_BYTES = 18 * 1024 * 1024  # what is uploaded: the organisation API refuses a request body over 20 MB
MAX_HTML_BYTES = 64 * 1024 * 1024  # the HTML once decoded: the web launcher refuses more
MAX_PLUGIN_BYTES = 5 * 1024 * 1024  # the one ES module of a plugin: the organisation API refuses more (maxBackofficePluginSize)
WIDGET_FILE = "widget.base64.gz"  # written by `up-sdk build-widgets`, with the published manifest beside it
WIDGET_MANIFEST = "widgets.json"
# The limits of the organisation API for a widget version.
MAX_WIDGET_COMPRESSED_BYTES = 300 * 1024
MAX_WIDGET_HTML_BYTES = 1024 * 1024
MAX_WIDGET_MANIFEST_BYTES = 16 * 1024
MAX_URL_ZIP_BYTES = 150 * 1024 * 1024  # the zip of a URL-mode build: the organisation API refuses more (story 052 game builds)
URL_INDEX = "index.html"  # at the root of a URL-mode build: the address of the mini-app serves it
URL_IGNORED = frozenset({".DS_Store", "Thumbs.db"})  # files a desktop adds that carry nothing
# The rules of the organisation API for a URL-mode build (up/backend internal/gamebuild, validation "static"), checked here so that a
# refused build fails before the upload. The server checks them again: these copies only fail faster.
URL_MAX_FILES = 2000
URL_MAX_FILE_BYTES = 100 * 1024 * 1024
URL_MAX_UNPACKED_BYTES = 400 * 1024 * 1024
URL_MAX_NAME_BYTES = 1024
URL_EXTENSIONS = frozenset(
    {
        "html", "js", "json", "css", "png", "jpg", "jpeg", "webp", "svg", "ico", "wasm", "data", "unityweb",
        "mp3", "ogg", "wav", "mp4", "webm", "ttf", "otf", "woff", "woff2", "txt", "bin", "br", "gz",
        "mjs", "map", "gif", "avif", "webmanifest",
    }
)
_NAME_PUNCTUATION = frozenset("._-+@()/ ")
# The SDK the miniapp was built with (story up/100): its package.json under <miniapp.dir>. The organisation API stores the version with
# the published version, so Studio can show it. miniapp_config.SDK_VERSION is the pattern the API accepts.
SDK_PACKAGE = "node_modules/@cloudparse/up-miniapps-sdk/package.json"
MAX_SDK_PACKAGE_BYTES = 1024 * 1024
_ZIP_DATE = (1980, 1, 1, 0, 0, 0)  # the earliest date a zip can hold: the same build gives the same bytes
_WHITESPACE = re.compile(rb"\s+")


def _inside_repository(relative: str, root: Path, what: str) -> Path:
    """The path under root, with no symbolic link on any component, staying inside root."""
    current = root
    for part in Path(relative).parts:
        current = current / part
        if current.is_symlink():
            raise miniapp_config.ConfigError(f"{what}: {relative} goes through a symbolic link")
    resolved = current.resolve()
    if not resolved.is_relative_to(root):
        raise miniapp_config.ConfigError(f"{what}: {relative} leaves the repository")
    return resolved


def _output_folder(out_dir: Path, root: Path, sources: list[Path]) -> Path:
    target = out_dir.resolve() if out_dir.is_absolute() else (root / out_dir).resolve()
    if not target.is_relative_to(root) or target == root:
        raise miniapp_config.ConfigError("the output folder must be a folder inside the repository")
    for source in sources:
        if target.is_relative_to(source) or source.is_relative_to(target):
            raise miniapp_config.ConfigError("the output folder must not overlap the sources")
    return target


def _open_new(target: Path) -> int:
    """A new regular file at target: an existing file is replaced, a symbolic link is refused and never followed."""
    if target.is_symlink():
        raise miniapp_config.ConfigError(f"{target.name} is a symbolic link: refusing to write through it")
    if target.exists():
        target.unlink()
    return os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)


def _check_bundle_file(data: bytes, what: str, name: str, max_html: int) -> None:
    """The bytes are one complete gzip stream of base64 text that decodes to non-empty UTF-8 HTML (what the launcher decodes)."""
    if data[:2] != b"\x1f\x8b":
        raise miniapp_config.ConfigError(f"{what}: {name} is not a gzip file")
    limit = max_html * 4 // 3 + 16  # base64 text of the largest accepted HTML
    too_big = f"{what}: {name} holds more than {max_html // (1024 * 1024)} MB of HTML"
    inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        text = inflater.decompress(data, limit + 1)
        complete = inflater.eof and not inflater.unused_data
    except zlib.error as error:
        raise miniapp_config.ConfigError(f"{what}: {name} is not a valid gzip file ({error})") from None
    if len(text) > limit or inflater.unconsumed_tail:
        raise miniapp_config.ConfigError(too_big)
    if not complete:
        raise miniapp_config.ConfigError(f"{what}: {name} is a truncated gzip file or has data after the gzip stream")
    try:
        html = base64.b64decode(_WHITESPACE.sub(b"", text), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        raise miniapp_config.ConfigError(f"{what}: {name} does not hold the base64 of UTF-8 HTML") from None
    if not html.strip():
        raise miniapp_config.ConfigError(f"{what}: {name} holds an empty page")
    if len(html.encode("utf-8")) > max_html:
        raise miniapp_config.ConfigError(too_big)


def _read_output(section: dict[str, Any], what: str, name: str, max_bytes: int, hint: str, root: Path) -> bytes:
    """The bytes of a file the build wrote in <dir>/<out>: no link, not empty, not larger than max_bytes."""
    relative = f"{section['dir']}/{section['out']}/{name}"
    source = _inside_repository(relative, root, f"{what}.out")
    if not source.is_file():
        raise miniapp_config.ConfigError(f"{what}: the build did not write {name} in {section['dir']}/{section['out']}: {hint}")
    info = source.lstat()
    if info.st_nlink > 1:
        raise miniapp_config.ConfigError(f"{what}: {relative} is a hard link")
    if info.st_size == 0:
        raise miniapp_config.ConfigError(f"{what}: {relative} is empty")
    if info.st_size > max_bytes:
        size = f"{max_bytes // 1024} KB" if what == "widgets" else f"{max_bytes // (1024 * 1024)} MB"
        raise miniapp_config.ConfigError(f"{what}: {relative} is more than {size}")
    return source.read_bytes()


def _write(target: Path, data: bytes) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(_open_new(target), "wb") as dst:
        dst.write(data)
    return target


def pack_miniapp(config: dict[str, Any], version: str, out_dir: Path, root: Path | None = None) -> Path:
    miniapp_config.check_version(version)
    root = (root or Path.cwd()).resolve()
    section = config["miniapp"]
    folder = _inside_repository(f"{section['dir']}/{section['out']}", root, "miniapp.out")
    target_dir = _output_folder(out_dir, root, [folder])
    hint = "the miniapp build must run `up-sdk build` (npm run build of a mini-app made with @cloudparse/up-miniapps-sdk)"
    data = _read_output(section, "miniapp", MINIAPP_FILE, MAX_COMPRESSED_BYTES, hint, root)
    _check_bundle_file(data, "miniapp", MINIAPP_FILE, MAX_HTML_BYTES)
    return _write(target_dir / f"miniapp-{version}.base64.gz", data)


def _url_build_files(folder: Path, relative: str) -> list[tuple[str, Path]]:
    """The files of a URL-mode build, as (name in the zip, path), sorted by name. Refuses links, special files and hard links."""
    files: list[tuple[str, Path]] = []
    for current, dirs, names in os.walk(folder):
        base = Path(current)
        for name in sorted(dirs + names):
            path = base / name
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode):
                raise miniapp_config.ConfigError(f"miniapp: {relative}/{path.relative_to(folder)} is a symbolic link")
            if stat.S_ISDIR(info.st_mode):
                continue
            if not stat.S_ISREG(info.st_mode):
                raise miniapp_config.ConfigError(f"miniapp: {relative}/{path.relative_to(folder)} is not a regular file")
            if name in URL_IGNORED:
                continue
            if info.st_nlink > 1:
                raise miniapp_config.ConfigError(f"miniapp: {relative}/{path.relative_to(folder)} is a hard link")
            files.append((path.relative_to(folder).as_posix(), path))
    return sorted(files)


def _extension(name: str) -> str:
    """The extension of the last segment, lower case, without the dot ("" when there is none)."""
    base = name.rsplit("/", 1)[-1]
    return base.rsplit(".", 1)[-1].lower() if "." in base else ""


def _check_url_build(files: list[tuple[str, Path]], relative: str) -> None:
    """The rules the organisation API applies to a URL-mode build: file count, names, extensions, sizes."""
    if len(files) > URL_MAX_FILES:
        raise miniapp_config.ConfigError(f"miniapp: {relative} holds {len(files)} files, the limit is {URL_MAX_FILES}")
    seen: set[str] = set()
    unpacked = 0
    for name, path in files:
        if len(name.encode("utf-8")) > URL_MAX_NAME_BYTES:
            raise miniapp_config.ConfigError(f"miniapp: a path of {relative} is longer than {URL_MAX_NAME_BYTES} bytes")
        if not all(ch.isalpha() or unicodedata.category(ch) == "Nd" or ch in _NAME_PUNCTUATION for ch in name):
            raise miniapp_config.ConfigError(
                f"miniapp: {name!r} holds a character a build file may not carry (allowed: letters, digits, space and . _ - + @ ( ) /)"
            )
        if name.lower() in seen:
            raise miniapp_config.ConfigError(f"miniapp: {name!r} appears twice (names are compared without case)")
        seen.add(name.lower())
        extension = _extension(name)
        if extension not in URL_EXTENSIONS:
            raise miniapp_config.ConfigError(f"miniapp: {name!r} has an extension a build may not carry ('.{extension}')")
        if extension in ("br", "gz"):
            inner = _extension(name[: -len(extension) - 1])
            if inner in ("", "br", "gz") or inner not in URL_EXTENSIONS:
                raise miniapp_config.ConfigError(f"miniapp: {name!r} is compressed but its content type ('.{inner}') is not allowed")
        size = path.stat().st_size
        if size > URL_MAX_FILE_BYTES:
            raise miniapp_config.ConfigError(f"miniapp: {name!r} is more than {URL_MAX_FILE_BYTES // (1024 * 1024)} MB")
        unpacked += size
        if unpacked > URL_MAX_UNPACKED_BYTES:
            raise miniapp_config.ConfigError(f"miniapp: {relative} is more than {URL_MAX_UNPACKED_BYTES // (1024 * 1024)} MB unpacked")


def pack_miniapp_url(config: dict[str, Any], version: str, out_dir: Path, root: Path | None = None) -> Path:
    """Zips the URL-mode build of miniapp.out into dist-ci/miniapp-<version>.zip, index.html at the root."""
    miniapp_config.check_version(version)
    root = (root or Path.cwd()).resolve()
    section = config["miniapp"]
    relative = f"{section['dir']}/{section['out']}"
    folder = _inside_repository(relative, root, "miniapp.out")
    target_dir = _output_folder(out_dir, root, [folder])
    hint = "the miniapp build must run `up-sdk build` of @cloudparse/up-miniapps-sdk 0.26.0 or newer"
    if not (folder / URL_INDEX).is_file():
        raise miniapp_config.ConfigError(f"miniapp: the build did not write {URL_INDEX} in {relative}: {hint}")
    if (folder / MINIAPP_FILE).exists():
        raise miniapp_config.ConfigError(
            f"miniapp: {relative} holds {MINIAPP_FILE}, a GZ bundle: the SDK ignored the URL mode. {hint}, "
            "or choose the GZ mode in Studio"
        )
    files = _url_build_files(folder, relative)
    _check_url_build(files, relative)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"miniapp-{version}.zip"
    with os.fdopen(_open_new(target), "wb") as raw, zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, path in files:
            entry = zipfile.ZipInfo(name, date_time=_ZIP_DATE)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            with open(path, "rb") as source, archive.open(entry, "w") as sink:
                shutil.copyfileobj(source, sink)
    if target.stat().st_size > MAX_URL_ZIP_BYTES:
        target.unlink()
        raise miniapp_config.ConfigError(f"miniapp: the zip of {relative} is more than {MAX_URL_ZIP_BYTES // (1024 * 1024)} MB")
    return target


def pack_widgets(config: dict[str, Any], version: str, out_dir: Path, root: Path | None = None) -> Path:
    """Writes the bundle and, beside it, the manifest the build published; returns the bundle."""
    miniapp_config.check_version(version)
    root = (root or Path.cwd()).resolve()
    section = config["widgets"]
    folder = _inside_repository(f"{section['dir']}/{section['out']}", root, "widgets.out")
    target_dir = _output_folder(out_dir, root, [folder])
    hint = "the widgets build must run `up-sdk build-widgets` (npm run build:widgets)"
    data = _read_output(section, "widgets", WIDGET_FILE, MAX_WIDGET_COMPRESSED_BYTES, hint, root)
    _check_bundle_file(data, "widgets", WIDGET_FILE, MAX_WIDGET_HTML_BYTES)
    manifest = _read_output(section, "widgets", WIDGET_MANIFEST, MAX_WIDGET_MANIFEST_BYTES, hint, root)
    try:
        parsed = json.loads(manifest.decode("utf-8"))
        # one line, whatever wrote the file: the upload refuses a field with a control character
        line = json.dumps(parsed, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except ValueError:  # a lone surrogate parses, but cannot be encoded
        parsed, line = None, b""
    if not isinstance(parsed, dict):
        raise miniapp_config.ConfigError(f"widgets: {WIDGET_MANIFEST} is not a JSON object")
    _write(target_dir / f"widgets-{version}.json", line)
    return _write(target_dir / f"widgets-{version}.base64.gz", data)


def pack_plugin(config: dict[str, Any], version: str, out_dir: Path, root: Path | None = None) -> Path:
    miniapp_config.check_version(version)
    root = (root or Path.cwd()).resolve()
    section = config["plugin"]
    relative = f"{section['dir']}/{section['out']}/{section['file']}"
    source = _inside_repository(relative, root, "plugin.file")
    target_dir = _output_folder(out_dir, root, [source.parent])
    if not source.is_file() or source.stat().st_size == 0:
        raise miniapp_config.ConfigError(f"plugin: the build did not produce {relative}")
    if source.stat().st_nlink > 1:
        raise miniapp_config.ConfigError(f"plugin: {relative} is a hard link")
    if source.stat().st_size > MAX_PLUGIN_BYTES:
        raise miniapp_config.ConfigError(f"plugin: {relative} is more than {MAX_PLUGIN_BYTES // (1024 * 1024)} MB")
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"plugin-{version}{source.suffix}"
    with open(source, "rb") as src, os.fdopen(_open_new(target), "wb") as dst:
        shutil.copyfileobj(src, dst)
    return target


def sdk_version(config: dict[str, Any], root: Path | None = None) -> str:
    """The version in <miniapp.dir>/node_modules/@cloudparse/up-miniapps-sdk/package.json, checked against miniapp_config.SDK_VERSION.
    Refuses a symbolic link on the way, a hard link, a path that leaves the repository, a file over MAX_SDK_PACKAGE_BYTES and a file that is not JSON."""
    root = (root or Path.cwd()).resolve()
    relative = f"{config['miniapp']['dir']}/{SDK_PACKAGE}"
    source = _inside_repository(relative, root, "miniapp.dir")
    if not source.is_file():
        raise miniapp_config.ConfigError(f"sdk-version: {relative} was not found")
    info = source.lstat()
    if info.st_nlink > 1:
        raise miniapp_config.ConfigError(f"sdk-version: {relative} is a hard link")
    if info.st_size > MAX_SDK_PACKAGE_BYTES:
        raise miniapp_config.ConfigError(f"sdk-version: {relative} is more than {MAX_SDK_PACKAGE_BYTES // (1024 * 1024)} MB")
    try:
        package = json.loads(source.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise miniapp_config.ConfigError(f"sdk-version: {relative} is not JSON") from None
    version = package.get("version") if isinstance(package, dict) else None
    if not isinstance(version, str) or not miniapp_config.SDK_VERSION.fullmatch(version):
        raise miniapp_config.ConfigError(f"sdk-version: {relative} has no valid version")
    return version


PACKERS = {"miniapp": pack_miniapp, "miniapp-url": pack_miniapp_url, "plugin": pack_plugin, "widgets": pack_widgets}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kind", choices=(*PACKERS, "sdk-version"))
    parser.add_argument("--version")
    parser.add_argument("--out", type=Path, default=Path("dist-ci"))
    parser.add_argument("--config", default="miniapp.yaml")
    args = parser.parse_args(argv)
    try:
        config = miniapp_config.load(Path(args.config))
        miniapp_config.validate(config)
        if args.kind == "sdk-version":
            if "miniapp" not in config:
                raise miniapp_config.ConfigError("sdk-version: miniapp.yaml has no `miniapp` section")
            print(sdk_version(config))
            return 0
        if args.version is None:
            parser.error(f"{args.kind} needs --version")
        print(PACKERS[args.kind](config, args.version, args.out))
    except miniapp_config.ConfigError as error:
        print(f"bundle: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
