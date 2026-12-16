import base64
import gzip
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".gitea" / "scripts"))

import bundle  # noqa: E402
import miniapp_config as mc  # noqa: E402

MINIAPP = {"miniapp": {"dir": "miniapp", "out": "dist"}}
PLUGIN = {"plugin": {"dir": "plugin", "out": "dist", "file": "plugin.mjs"}}


WIDGETS = {"widgets": {"dir": "miniapp", "out": "dist"}}


class BundleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, self.cwd)

    def make_miniapp(self, html: str = "<html><body>é</body></html>") -> bytes:
        """What `up-sdk build` writes: dist/index.html and dist/index.base64.gz = gzip(base64(html))."""
        (self.root / "miniapp/dist").mkdir(parents=True)
        (self.root / "miniapp/dist/index.html").write_text(html)
        packed = gzip.compress(base64.b64encode(html.encode("utf-8")))
        (self.root / "miniapp/dist/index.base64.gz").write_bytes(packed)
        return packed

    def write_miniapp_file(self, data: bytes) -> None:
        (self.root / "miniapp/dist").mkdir(parents=True, exist_ok=True)
        (self.root / "miniapp/dist/index.base64.gz").write_bytes(data)

    def make_widgets(self, html: bytes = b"<html>w</html>", manifest: str = '{\n "manifestVersion": 1\n}') -> bytes:
        """What `up-sdk build-widgets` writes."""
        (self.root / "miniapp/dist").mkdir(parents=True, exist_ok=True)
        packed = gzip.compress(base64.b64encode(html))
        (self.root / "miniapp/dist/widget.base64.gz").write_bytes(packed)
        (self.root / "miniapp/dist/widgets.json").write_text(manifest)
        return packed

    def test_widgets_give_the_bundle_and_a_one_line_manifest(self) -> None:
        packed = self.make_widgets()
        target = bundle.pack_widgets(WIDGETS, "1.2.3", Path("dist-ci"))
        self.assertEqual(target.name, "widgets-1.2.3.base64.gz")
        self.assertEqual(target.read_bytes(), packed)
        self.assertEqual((target.parent / "widgets-1.2.3.json").read_text(), '{"manifestVersion":1}')

    def test_widgets_over_a_limit_or_incomplete_are_refused(self) -> None:
        cases = {
            "html too large": ({"html": b"<p>" * 400_000}, "more than 1 MB"),
            "bundle too large": ({"html": os.urandom(400_000)}, "more than 300 KB"),
            "manifest not an object": ({"manifest": "[]"}, "not a JSON object"),
            "manifest not JSON": ({"manifest": "{"}, "not a JSON object"),
            "manifest too large": ({"manifest": '{"a":"' + "a" * 17_000 + '"}'}, "more than 16 KB"),
        }
        for name, (files, message) in cases.items():
            with self.subTest(name):
                self.make_widgets(**files)
                with self.assertRaisesRegex(mc.ConfigError, message):
                    bundle.pack_widgets(WIDGETS, "1.0.0", Path("dist-ci"))
                self.assertFalse(list((self.root / "dist-ci").glob("widgets-*")), "nothing is written when a file is refused")
        self.make_widgets()
        (self.root / "miniapp/dist/widgets.json").unlink()
        with self.assertRaisesRegex(mc.ConfigError, "did not write widgets.json.*build-widgets"):
            bundle.pack_widgets(WIDGETS, "1.0.0", Path("dist-ci"))

    def test_miniapp_file_is_copied_as_it_is(self) -> None:
        packed = self.make_miniapp()
        target = bundle.pack_miniapp(MINIAPP, "1.2.3", Path("dist-ci"))
        self.assertEqual(target.name, "miniapp-1.2.3.base64.gz")
        self.assertEqual(target.read_bytes(), packed, "the platform checksum is the one of the file the SDK wrote")

    def test_a_real_up_sdk_output_with_wrapped_base64_is_accepted(self) -> None:
        html = "<html>" + "x" * 500 + "</html>"
        wrapped = base64.encodebytes(html.encode())  # lines of 76 characters, like the base64 tool
        self.write_miniapp_file(gzip.compress(wrapped))
        self.assertTrue(bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci")).exists())

    def test_a_missing_file_says_to_run_up_sdk_build(self) -> None:
        (self.root / "miniapp/dist").mkdir(parents=True)
        (self.root / "miniapp/dist/index.html").write_text("<html/>")
        with self.assertRaisesRegex(mc.ConfigError, r"did not write index\.base64\.gz.*up-sdk build"):
            bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))

    def test_a_file_that_is_not_what_the_launcher_reads_is_refused(self) -> None:
        cases = {
            "not gzip": (b"<html/>", "not a gzip file"),
            "a tar.gz of the folder": (gzip.compress(b"index.html\x00" + b"0" * 600), "base64"),
            "gzip of raw html": (gzip.compress(b"<html><body>hello world</body></html>"), "base64"),
            "base64 of bytes that are not UTF-8": (gzip.compress(base64.b64encode(b"\xff\xfe\xfd")), "UTF-8"),
            "empty page": (gzip.compress(base64.b64encode(b"   ")), "empty page"),
            "truncated gzip": (gzip.compress(base64.b64encode(b"<html>" + b"a" * 2000 + b"</html>"))[:-12], "truncated"),
            "data after the stream": (gzip.compress(base64.b64encode(b"<html/>")) + b"junk", "after the gzip stream"),
            "bad gzip body": (b"\x1f\x8b" + b"\x00" * 20, "valid gzip"),
        }
        for name, (data, message) in cases.items():
            with self.subTest(name):
                self.write_miniapp_file(data)
                with self.assertRaisesRegex(mc.ConfigError, message):
                    bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))
                self.assertFalse(list((self.root / "dist-ci").glob("miniapp-*")), "nothing is written when the file is refused")

    def test_version_is_checked(self) -> None:
        self.make_miniapp()
        for bad in ("../x", "1.2", 'a".base64.gz', "1.2.3\n"):
            with self.subTest(bad), self.assertRaises(mc.ConfigError):
                bundle.pack_miniapp(MINIAPP, bad, Path("dist-ci"))

    def test_empty_output_refused(self) -> None:
        (self.root / "miniapp/dist").mkdir(parents=True)
        with self.assertRaisesRegex(mc.ConfigError, "did not write"):
            bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))
        self.write_miniapp_file(b"")
        with self.assertRaisesRegex(mc.ConfigError, "empty"):
            bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))

    def test_a_symlinked_miniapp_file_is_refused(self) -> None:
        packed = self.make_miniapp()
        (self.root / "miniapp/dist/index.base64.gz").unlink()
        real = self.root / "real.gz"
        real.write_bytes(packed)
        os.symlink(real, self.root / "miniapp/dist/index.base64.gz")
        with self.assertRaisesRegex(mc.ConfigError, "symbolic link"):
            bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))

    def test_symlinked_dir_out_and_file_are_refused(self) -> None:
        outside = self.root.parent / (self.root.name + "-outside")
        outside.mkdir()
        self.addCleanup(outside.rmdir)
        (outside / "index.html").write_text("x")
        self.addCleanup((outside / "index.html").unlink)
        (outside / "index.base64.gz").write_bytes(gzip.compress(base64.b64encode(b"<html/>")))
        self.addCleanup((outside / "index.base64.gz").unlink)
        (self.root / "miniapp").symlink_to(outside)
        with self.assertRaisesRegex(mc.ConfigError, "symbolic link"):
            bundle.pack_miniapp({"miniapp": {"dir": "miniapp", "out": "."}}, "1.0.0", Path("dist-ci"))
        (self.root / "miniapp").unlink()
        (self.root / "miniapp").mkdir()
        (self.root / "miniapp" / "dist").symlink_to(outside)
        with self.assertRaisesRegex(mc.ConfigError, "symbolic link"):
            bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))
        (self.root / "plugin/dist").mkdir(parents=True)
        (self.root / "plugin/dist/plugin.mjs").symlink_to(outside / "index.html")
        with self.assertRaisesRegex(mc.ConfigError, "symbolic link"):
            bundle.pack_plugin(PLUGIN, "1.0.0", Path("dist-ci"))

    def test_a_path_that_leaves_the_repository_is_refused(self) -> None:
        for section in ({"dir": "..", "out": "dist"}, {"dir": "a", "out": "../../x"}):
            with self.subTest(section), self.assertRaises(mc.ConfigError):
                bundle.pack_miniapp({"miniapp": section}, "1.0.0", Path("dist-ci"))

    def test_output_folder_must_not_overlap_the_sources_or_be_the_root(self) -> None:
        self.make_miniapp()
        for out in (Path("miniapp/dist"), Path("miniapp/dist/sub"), Path("miniapp"), Path("."), Path("/tmp/elsewhere")):
            with self.subTest(out), self.assertRaises(mc.ConfigError):
                bundle.pack_miniapp(MINIAPP, "1.0.0", out)

    def test_plugin_is_one_module(self) -> None:
        (self.root / "plugin/dist").mkdir(parents=True)
        (self.root / "plugin/dist/plugin.mjs").write_text("export default {}")
        target = bundle.pack_plugin(PLUGIN, "1.2.3", Path("dist-ci"))
        self.assertEqual(target.name, "plugin-1.2.3.mjs")
        self.assertEqual(target.read_text(), "export default {}")

    def test_missing_plugin_build_refused(self) -> None:
        with self.assertRaisesRegex(mc.ConfigError, "did not produce"):
            bundle.pack_plugin(PLUGIN, "1.0.0", Path("dist-ci"))

    def test_a_hard_link_in_the_output_is_refused(self) -> None:
        self.make_miniapp()
        os.link(self.root / "miniapp/dist/index.base64.gz", self.root / "miniapp/dist/copy.gz")
        with self.assertRaisesRegex(mc.ConfigError, "hard link"):
            bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))

    def test_the_sizes_are_capped(self) -> None:
        self.make_miniapp()
        with mock.patch.object(bundle, "MAX_COMPRESSED_BYTES", 5):
            with self.assertRaisesRegex(mc.ConfigError, "MB"):
                bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))
        with mock.patch.object(bundle, "MAX_HTML_BYTES", 8):
            with self.assertRaisesRegex(mc.ConfigError, "more than 0 MB of HTML"):
                bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))
        self.assertFalse(list((self.root / "dist-ci").glob("miniapp-*")), "nothing is written when a limit is hit")

    def test_a_gzip_bomb_is_stopped_while_inflating(self) -> None:
        self.write_miniapp_file(gzip.compress(b"A" * (3 * 1024 * 1024)))
        with mock.patch.object(bundle, "MAX_HTML_BYTES", 1024):
            with self.assertRaisesRegex(mc.ConfigError, "of HTML"):
                bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))

    def test_the_plugin_size_is_capped_and_hard_links_are_refused(self) -> None:
        (self.root / "plugin/dist").mkdir(parents=True)
        (self.root / "plugin/dist/plugin.mjs").write_text("export default {}")
        with mock.patch.object(bundle, "MAX_PLUGIN_BYTES", 3):
            with self.assertRaisesRegex(mc.ConfigError, "MB"):
                bundle.pack_plugin(PLUGIN, "1.0.0", Path("dist-ci"))
        os.link(self.root / "plugin/dist/plugin.mjs", self.root / "plugin/dist/other.mjs")
        with self.assertRaisesRegex(mc.ConfigError, "hard link"):
            bundle.pack_plugin(PLUGIN, "1.0.0", Path("dist-ci"))

    def test_a_target_that_is_a_symbolic_link_is_never_written_through(self) -> None:
        self.make_miniapp()
        victim = self.root / "victim.txt"
        victim.write_text("keep")
        (self.root / "dist-ci").mkdir()
        (self.root / "dist-ci" / "miniapp-1.0.0.base64.gz").symlink_to(victim)
        with self.assertRaisesRegex(mc.ConfigError, "symbolic link"):
            bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))
        self.assertEqual(victim.read_text(), "keep")
        (self.root / "plugin/dist").mkdir(parents=True)
        (self.root / "plugin/dist/plugin.mjs").write_text("x")
        (self.root / "dist-ci" / "plugin-1.0.0.mjs").symlink_to(victim)
        with self.assertRaisesRegex(mc.ConfigError, "symbolic link"):
            bundle.pack_plugin(PLUGIN, "1.0.0", Path("dist-ci"))
        self.assertEqual(victim.read_text(), "keep")

    def test_an_existing_regular_target_is_replaced(self) -> None:
        packed = self.make_miniapp()
        bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))
        target = bundle.pack_miniapp(MINIAPP, "1.0.0", Path("dist-ci"))
        self.assertEqual(target.read_bytes(), packed)


class UrlBuildTest(unittest.TestCase):
    """The zip of a URL-mode build (story 095): what POST .../game-builds takes."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, self.cwd)
        self.dist = self.root / "miniapp/dist"

    def make_url_build(self) -> None:
        """What `up-sdk build --mode url` writes: index.html at the root, the chunks and assets beside it."""
        (self.dist / "assets").mkdir(parents=True)
        (self.dist / "index.html").write_text('<script type="module" src="./assets/index-1.js"></script>')
        (self.dist / "assets/index-1.js").write_text("console.log(1)")
        (self.dist / "assets/index-1.css").write_text("body{}")

    def test_the_zip_holds_every_file_with_index_at_the_root(self) -> None:
        self.make_url_build()
        target = bundle.pack_miniapp_url(MINIAPP, "1.2.3", Path("dist-ci"))
        self.assertEqual(target, self.root / "dist-ci/miniapp-1.2.3.zip")
        with zipfile.ZipFile(target) as archive:
            self.assertEqual(archive.namelist(), ["assets/index-1.css", "assets/index-1.js", "index.html"])
            self.assertEqual(archive.read("assets/index-1.js"), b"console.log(1)")
            for entry in archive.infolist():
                self.assertEqual(entry.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertEqual(entry.external_attr >> 16 & 0o777, 0o644)

    def test_the_zip_is_the_same_bytes_for_the_same_build(self) -> None:
        self.make_url_build()
        first = bundle.pack_miniapp_url(MINIAPP, "1.2.3", Path("dist-ci")).read_bytes()
        os.utime(self.dist / "index.html", (1, 1))
        second = bundle.pack_miniapp_url(MINIAPP, "1.2.3", Path("dist-ci")).read_bytes()
        self.assertEqual(first, second)

    def test_desktop_files_are_left_out(self) -> None:
        self.make_url_build()
        (self.dist / ".DS_Store").write_bytes(b"x")
        (self.dist / "assets/Thumbs.db").write_bytes(b"x")
        with zipfile.ZipFile(bundle.pack_miniapp_url(MINIAPP, "1.2.3", Path("dist-ci"))) as archive:
            self.assertNotIn(".DS_Store", archive.namelist())
            self.assertNotIn("assets/Thumbs.db", archive.namelist())

    def test_a_build_without_index_is_refused(self) -> None:
        self.make_url_build()
        (self.dist / "index.html").unlink()
        with self.assertRaisesRegex(mc.ConfigError, "index.html"):
            bundle.pack_miniapp_url(MINIAPP, "1.2.3", Path("dist-ci"))

    def test_a_gz_bundle_in_the_folder_means_an_old_sdk(self) -> None:
        self.make_url_build()
        (self.dist / "index.base64.gz").write_bytes(b"x")
        with self.assertRaisesRegex(mc.ConfigError, "0.26.0"):
            bundle.pack_miniapp_url(MINIAPP, "1.2.3", Path("dist-ci"))

    def test_links_are_refused(self) -> None:
        outside = self.root / "secret.txt"
        outside.write_text("secret")
        for make in (
            lambda: (self.dist / "assets/leak.txt").symlink_to(outside),
            lambda: (self.dist / "linked").symlink_to(self.root, target_is_directory=True),
            lambda: os.link(outside, self.dist / "assets/hard.txt"),
        ):
            with self.subTest(make=make):
                shutil.rmtree(self.dist, ignore_errors=True)
                self.make_url_build()
                make()
                with self.assertRaisesRegex(mc.ConfigError, "link"):
                    bundle.pack_miniapp_url(MINIAPP, "1.2.3", Path("dist-ci"))

    def test_a_zip_over_the_limit_is_refused_and_removed(self) -> None:
        self.make_url_build()
        with mock.patch.object(bundle, "MAX_URL_ZIP_BYTES", 10):
            with self.assertRaisesRegex(mc.ConfigError, "more than"):
                bundle.pack_miniapp_url(MINIAPP, "1.2.3", Path("dist-ci"))
        self.assertFalse((self.root / "dist-ci/miniapp-1.2.3.zip").exists())

    def test_the_rules_of_the_organisation_api_are_checked_before_the_upload(self) -> None:
        refused = {
            "assets/run.php": "extension",
            "assets/noext": "extension",
            "assets/app.exe.gz": "compressed",
            "assets/app.gz.br": "compressed",
            "assets/a$b.js": "character",
        }
        for name, message in refused.items():
            with self.subTest(name):
                shutil.rmtree(self.dist, ignore_errors=True)
                self.make_url_build()
                (self.dist / name).write_text("x")
                with self.assertRaisesRegex(mc.ConfigError, message):
                    bundle.pack_miniapp_url(MINIAPP, "1.2.3", Path("dist-ci"))
                self.assertFalse((self.root / "dist-ci/miniapp-1.2.3.zip").exists())

    def test_names_that_differ_only_by_case_are_refused(self) -> None:
        """Checked on the list: a case-insensitive file system (macOS) cannot hold both files."""
        self.make_url_build()
        files = [("assets/App.js", self.dist / "index.html"), ("assets/app.js", self.dist / "index.html")]
        with self.assertRaisesRegex(mc.ConfigError, "twice"):
            bundle._check_url_build(files, "miniapp/dist")

    def test_allowed_names_pass(self) -> None:
        self.make_url_build()
        for name in ("assets/app.js.br", "assets/data.json.gz", "assets/Ünïcode (1)+@_.mjs", "assets/app.js.map", "site.webmanifest"):
            (self.dist / name).write_text("x")
        with zipfile.ZipFile(bundle.pack_miniapp_url(MINIAPP, "1.2.3", Path("dist-ci"))) as archive:
            self.assertIn("assets/app.js.br", archive.namelist())

    def test_the_count_and_size_caps_are_checked(self) -> None:
        cases = {
            "URL_MAX_FILES": (2, "3 files, the limit is 2"),
            "URL_MAX_FILE_BYTES": (10, "more than"),
            "URL_MAX_UNPACKED_BYTES": (20, "unpacked"),
        }
        for limit, (value, message) in cases.items():
            with self.subTest(limit):
                shutil.rmtree(self.dist, ignore_errors=True)
                self.make_url_build()
                with mock.patch.object(bundle, limit, value), self.assertRaisesRegex(mc.ConfigError, message):
                    bundle.pack_miniapp_url(MINIAPP, "1.2.3", Path("dist-ci"))

    def test_version_and_output_folder_are_checked(self) -> None:
        self.make_url_build()
        with self.assertRaises(mc.ConfigError):
            bundle.pack_miniapp_url(MINIAPP, "../1.2.3", Path("dist-ci"))
        with self.assertRaises(mc.ConfigError):
            bundle.pack_miniapp_url(MINIAPP, "1.2.3", Path("miniapp/dist/out"))



class SdkVersionTest(unittest.TestCase):
    """The SDK version the miniapp was built with (story up/100)."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.package = self.root / "miniapp" / bundle.SDK_PACKAGE

    def write_package(self, text: str) -> None:
        self.package.parent.mkdir(parents=True, exist_ok=True)
        self.package.write_text(text)

    def test_the_version_of_the_installed_sdk_is_read(self) -> None:
        for version in ("0.27.0", "1.2.3-beta.1", "10.0.0-rc-2"):
            with self.subTest(version):
                self.write_package(f'{{"name": "@cloudparse/up-miniapps-sdk", "version": "{version}"}}')
                self.assertEqual(bundle.sdk_version(MINIAPP, self.root), version)

    def test_a_missing_invalid_or_foreign_file_is_refused(self) -> None:
        with self.assertRaisesRegex(mc.ConfigError, "was not found"):
            bundle.sdk_version(MINIAPP, self.root)
        cases = {
            "not JSON": "{",
            "not an object": "[]",
            "no version": "{}",
            "not a string": '{"version": 1}',
            "two parts": '{"version": "1.2"}',
            "leading zero": '{"version": "01.2.3"}',
            "new line": '{"version": "1.2.3\\n"}',
            "build metadata": '{"version": "1.2.3+abc"}',
            "long pre-release": '{"version": "1.2.3-' + "a" * 41 + '"}',
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.write_package(text)
                with self.assertRaises(mc.ConfigError):
                    bundle.sdk_version(MINIAPP, self.root)

    def test_a_symbolic_link_or_a_path_outside_the_repository_is_refused(self) -> None:
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        real = Path(outside.name) / "sdk"
        real.mkdir()
        (real / "package.json").write_text('{"version": "0.27.0"}')
        self.package.parent.parent.mkdir(parents=True)
        self.package.parent.symlink_to(real)
        with self.assertRaisesRegex(mc.ConfigError, "symbolic link"):
            bundle.sdk_version(MINIAPP, self.root)

    def test_a_file_over_the_limit_is_refused(self) -> None:
        self.write_package('{"version": "0.27.0"}')
        with mock.patch.object(bundle, "MAX_SDK_PACKAGE_BYTES", 4), self.assertRaisesRegex(mc.ConfigError, "more than"):
            bundle.sdk_version(MINIAPP, self.root)

    def test_the_command_prints_the_version_or_fails_with_a_reason(self) -> None:
        cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, cwd)
        Path("miniapp.yaml").write_text(
            "version: 2\nuuid: 5b5101d1-0f4c-4b7e-9a35-2d6f1f0c7a11\nslug: atlas\nname: Atlas\n"
            "miniapp:\n  dir: miniapp\n  build: npm run build\n  out: dist\n"
        )
        with mock.patch("sys.stdout") as out, mock.patch("sys.stderr") as err:
            self.assertEqual(bundle.main(["sdk-version"]), 1)
        self.assertIn("was not found", "".join(c.args[0] for c in err.write.call_args_list))
        self.write_package('{"version": "0.27.0"}')
        with mock.patch("sys.stdout") as out:
            self.assertEqual(bundle.main(["sdk-version"]), 0)
        self.assertEqual("".join(c.args[0] for c in out.write.call_args_list), "0.27.0\n")


if __name__ == "__main__":
    unittest.main()
