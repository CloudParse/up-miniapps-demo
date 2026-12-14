"""Pack what the build produced into the file the platform stores.

Usage: bundle.py miniapp --version 1.2.3 --out dist-ci     -> dist-ci/miniapp-1.2.3.base64.gz (the index.base64.gz of miniapp.out)
       bundle.py plugin  --version 1.2.3 --out dist-ci     -> dist-ci/plugin-1.2.3.mjs (the one ES module the backoffice loads)
       bundle.py widgets --version 1.2.3 --out dist-ci     -> dist-ci/widgets-1.2.3.base64.gz and dist-ci/widgets-1.2.3.json
Prints the path of the file written. Reads miniapp.yaml of the current directory (the repository root).
The mini-app file is the one `up-sdk build` writes next to dist/index.html: gzip(base64(the single-file HTML)). The shell and the web
launcher read exactly that format, and the platform stores the file as it is (its SHA-256 is the artifact checksum), so it is checked and
copied, never rebuilt.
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
import sys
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


PACKERS = {"miniapp": pack_miniapp, "plugin": pack_plugin, "widgets": pack_widgets}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kind", choices=tuple(PACKERS))
    parser.add_argument("--version", required=True)
    parser.add_argument("--out", type=Path, default=Path("dist-ci"))
    parser.add_argument("--config", default="miniapp.yaml")
    args = parser.parse_args(argv)
    try:
        config = miniapp_config.load(Path(args.config))
        miniapp_config.validate(config)
        print(PACKERS[args.kind](config, args.version, args.out))
    except miniapp_config.ConfigError as error:
        print(f"bundle: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
