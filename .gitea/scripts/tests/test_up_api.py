import json
import os
import ssl
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".gitea" / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import ci_http  # noqa: E402
import miniapp_config  # noqa: E402
import up_api  # noqa: E402
from mock_server import MockServer  # noqa: E402

APP = "5b5101d1-0f4c-4b7e-9a35-2d6f1f0c7a11"
REPO = "demo/demo-atlas-5b51"
JOB = "0123456789abcdef0123456789abcdef01234567"


class LocalHttp(unittest.TestCase):
    """The mock server speaks plain http, which the scripts refuse unless a development cluster says otherwise."""

    def setUp(self) -> None:
        patcher = unittest.mock.patch.dict(os.environ, {"UP_CI_ALLOW_HTTP": "true"})
        patcher.start()
        self.addCleanup(patcher.stop)


import unittest.mock  # noqa: E402


def token_or(answer):
    def responder(method: str, path: str, headers: dict, body: bytes):
        return (200, {"token": "jwt-1", "expiresAt": 1800}) if path.endswith("/ci/token") else answer

    return responder


class UpApiTest(LocalHttp):
    def test_token_then_publish_miniapp_with_form_fields(self) -> None:
        with MockServer(token_or((201, {"uuid": "x"}))) as server, tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "miniapp-1.0.1.base64.gz"
            bundle.write_bytes(b"\x1f\x8bdata")
            up_api.Client(server.url + "/api/v1", APP, REPO, JOB).publish("miniapp", "1.0.1", bundle)
            token_call, publish = server.calls
            self.assertEqual(json.loads(token_call["body"]), {"applicationUuid": APP, "repository": REPO, "jobToken": JOB})
            self.assertEqual(publish["path"], f"/api/v1/admin/applications/{APP}/artifacts")
            self.assertEqual(publish["headers"]["authorization"], "Bearer jwt-1")
            self.assertIn(b'name="version"\r\n\r\n1.0.1', publish["body"])
            self.assertNotIn(b'name="changelog"', publish["body"])
            self.assertIn(b'filename="miniapp-1.0.1.base64.gz"', publish["body"])

    def test_publish_plugin_activates(self) -> None:
        with MockServer(token_or((201, {}))) as server, tempfile.TemporaryDirectory() as tmp:
            module = Path(tmp) / "plugin-1.0.1.mjs"
            module.write_text("export default {}")
            up_api.Client(server.url, APP, REPO, JOB).publish("plugin", "1.0.1", module)
            publish = server.calls[-1]
            self.assertEqual(publish["path"], f"/admin/applications/{APP}/backoffice-plugin/artifacts")
            self.assertIn(b'name="activate"\r\n\r\ntrue', publish["body"])

    def test_publish_widgets_sends_the_manifest_and_activates(self) -> None:
        with MockServer(token_or((201, {}))) as server, tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "widgets-1.0.1.base64.gz"
            bundle.write_bytes(b"\x1f\x8bdata")
            manifest = Path(tmp) / "widgets-1.0.1.json"
            manifest.write_text('{"manifestVersion":1}')
            up_api.Client(server.url, APP, REPO, JOB).publish("widgets", "1.0.1", bundle, manifest)
            publish = server.calls[-1]
            self.assertEqual(publish["path"], f"/admin/applications/{APP}/widgets/artifacts")
            self.assertIn(b'name="activate"\r\n\r\ntrue', publish["body"])
            self.assertIn(b'name="manifest"\r\n\r\n{"manifestVersion":1}', publish["body"])
            self.assertIn(b'filename="widgets-1.0.1.base64.gz"', publish["body"])

    def test_widgets_without_a_manifest_are_not_published(self) -> None:
        with MockServer(token_or((201, {}))) as server, tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "widgets-1.0.1.base64.gz"
            bundle.write_bytes(b"\x1f\x8bdata")
            with self.assertRaisesRegex(up_api.ci_http.ApiError, "manifest"):
                up_api.Client(server.url, APP, REPO, JOB).publish("widgets", "1.0.1", bundle)
            self.assertEqual(server.calls, [])

    def test_deploy_sends_the_tag_and_nothing_else(self) -> None:
        with MockServer(token_or((202, {}))) as server:
            up_api.Client(server.url, APP, REPO, JOB).deploy_component("1.4.2")
            call = server.calls[-1]
            self.assertEqual(call["path"], f"/admin/applications/{APP}/custom-component/deploy")
            self.assertEqual(json.loads(call["body"]), {"tag": "1.4.2"})

    def test_a_bad_version_never_reaches_the_server(self) -> None:
        with MockServer(token_or((201, {}))) as server, tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "b.base64.gz"
            bundle.write_bytes(b"x")
            client = up_api.Client(server.url, APP, REPO, JOB)
            for bad in ('1.0.0"; filename="x', "1.0.0\r\nX: y", "../1.0.0", "1.0", "latest", "1.0.0\n"):
                with self.subTest(bad):
                    with self.assertRaises(miniapp_config.ConfigError):
                        client.publish("miniapp", bad, bundle)
                    with self.assertRaises(miniapp_config.ConfigError):
                        client.deploy_component(bad)
            self.assertEqual(server.calls, [])

    def test_multipart_refuses_injection_in_names_and_values(self) -> None:
        for filename in ('a"; name="version', "a\r\nb", "../a", "a b", ""):
            with self.subTest(filename), self.assertRaises(ci_http.ApiError):
                ci_http.multipart({"version": "1.0.0"}, "file", filename, b"x")
        with self.assertRaises(ci_http.ApiError):
            ci_http.multipart({"version": "1.0.0\r\n--x"}, "file", "a.bin", b"x")
        with self.assertRaises(ci_http.ApiError):
            ci_http.multipart({'ver"sion': "1"}, "file", "a.bin", b"x")

    def test_deploy_error_message_is_cut_and_cleaned(self) -> None:
        long = "tag not in the registry\x1b[31m" + "A" * 1000
        with MockServer(token_or((409, {"message": long}))) as server:
            with self.assertRaises(ci_http.ApiError) as raised:
                up_api.Client(server.url, APP, REPO, JOB).deploy_component("1.0.0")
            self.assertEqual(raised.exception.status, 409)
            self.assertNotIn("\x1b", str(raised.exception))
            self.assertLess(len(str(raised.exception)), 260)

    def test_token_refused(self) -> None:
        with MockServer(lambda *a: (401, {"message": "invalid client"})) as server:
            with self.assertRaisesRegex(ci_http.ApiError, "invalid client"):
                up_api.Client(server.url, APP, REPO, "bad").token()

    def test_redirects_are_never_followed(self) -> None:
        def responder(method: str, path: str, headers: dict, body: bytes):
            if path == "/elsewhere":
                return 200, {"token": "stolen"}
            return 302, None, {"Location": "/elsewhere"}

        with MockServer(responder) as server:
            with self.assertRaisesRegex(ci_http.ApiError, "redirect"):
                up_api.Client(server.url, APP, REPO, JOB).token()
            self.assertEqual([c["path"] for c in server.calls], ["/ci/token"])

    def test_non_json_answer_is_an_error(self) -> None:
        def responder(method: str, path: str, headers: dict, body: bytes):
            return 200, "not an object"

        with MockServer(responder) as server:
            with self.assertRaises(ci_http.ApiError):
                up_api.Client(server.url, APP, REPO, JOB).token()

    def test_unreachable_server_and_missing_env(self) -> None:
        with self.assertRaisesRegex(ci_http.ApiError, "cannot reach"):
            up_api.Client("http://127.0.0.1:9", APP, REPO, JOB).token()
        with unittest.mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("UP_API_URL", None)
            with self.assertRaisesRegex(ci_http.ApiError, "UP_API_URL is not set"):
                up_api.Client.from_env(APP)

    def test_the_environment_of_a_job(self) -> None:
        env = {"UP_API_URL": "https://api.acme.example/api/v1", "UP_REPOSITORY": REPO, "UP_JOB_TOKEN": JOB}
        with unittest.mock.patch.dict(os.environ, env):
            client = up_api.Client.from_env(APP)
            self.assertEqual(client._credentials, {"applicationUuid": APP, "repository": REPO, "jobToken": JOB})
        for missing in ("UP_REPOSITORY", "UP_JOB_TOKEN"):
            with unittest.mock.patch.dict(os.environ, {k: v for k, v in env.items() if k != missing}, clear=False):
                os.environ.pop(missing, None)
                with self.assertRaisesRegex(ci_http.ApiError, f"{missing} is not set"):
                    up_api.Client.from_env(APP)

    def test_a_bad_repository_or_token_never_reaches_the_server(self) -> None:
        for bad in ("demo", "demo/", "/x", "demo/x/y", "../x", "demo/x y", "demo/x\n", ""):
            with self.subTest(bad), self.assertRaises(ci_http.ApiError):
                up_api.Client("https://api.acme.example/api/v1", APP, bad, JOB)
        for bad in ("", "x" * 257):
            with self.subTest(len(bad)), self.assertRaises(ci_http.ApiError):
                up_api.Client("https://api.acme.example/api/v1", APP, REPO, bad)

    def test_the_client_only_offers_publish_and_deploy(self) -> None:
        names = {name for name in dir(up_api.Client) if not name.startswith("_")}
        self.assertEqual(names, {"from_env", "token", "deploy_mode", "publish", "deploy_component"})


class DeployModeTest(LocalHttp):
    """The deployment mode set in Studio (story 095), read by the frontend workflow before its build."""

    def mode(self, answer: tuple) -> tuple[str, MockServer]:
        with MockServer(token_or(answer)) as server:
            return up_api.Client(server.url, APP, REPO, JOB).deploy_mode(), server

    def test_url_and_gz_are_read_with_the_session(self) -> None:
        for mode in ("url", "gz"):
            with self.subTest(mode):
                got, server = self.mode((200, {"deployMode": mode, "kind": "miniapp", "hostingAvailable": True}))
                self.assertEqual(got, mode)
                call = server.calls[-1]
                self.assertEqual((call["method"], call["path"]), ("GET", f"/admin/applications/{APP}/deploy-mode"))
                self.assertEqual(call["headers"]["authorization"], "Bearer jwt-1")

    def test_a_backend_without_the_route_is_gz(self) -> None:
        self.assertEqual(self.mode((404, {"message": "Not Found"}))[0], "gz")

    def test_a_404_of_the_token_route_is_an_error_not_gz(self) -> None:
        with MockServer(lambda *a: (404, {"message": "Not Found"})) as server:
            with self.assertRaises(ci_http.ApiError) as raised:
                up_api.Client(server.url, APP, REPO, JOB).deploy_mode()
            self.assertEqual(raised.exception.status, 404)

    def test_url_without_hosting_fails_with_a_readable_message(self) -> None:
        with self.assertRaisesRegex(ci_http.ApiError, "choose the GZ mode in Studio"):
            self.mode((200, {"deployMode": "url", "kind": "miniapp", "hostingAvailable": False}))

    def test_gz_without_hosting_is_gz(self) -> None:
        self.assertEqual(self.mode((200, {"deployMode": "gz", "kind": "miniapp", "hostingAvailable": False}))[0], "gz")

    def test_an_unknown_answer_is_an_error(self) -> None:
        for answer in ({"deployMode": "zip"}, {}, ["url"], {"deployMode": None}):
            with self.subTest(answer), self.assertRaises(ci_http.ApiError):
                self.mode((200, answer))
        with self.assertRaises(ci_http.ApiError):
            self.mode((500, {"message": "boom"}))

    def test_the_command_needs_a_miniapp_section_and_calls_nothing_without_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "miniapp.yaml"
            config.write_text(f"version: 2\nuuid: {APP}\nslug: atlas\nname: Atlas\n")
            with unittest.mock.patch.dict(os.environ, {"UP_API_URL": "http://127.0.0.1:9", "UP_REPOSITORY": REPO, "UP_JOB_TOKEN": JOB}):
                self.assertEqual(up_api.main(["--config", str(config), "deploy-mode"]), 1)


class HostedBuildPublishTest(LocalHttp):
    def test_url_build_goes_to_the_hosted_build_route(self) -> None:
        with MockServer(token_or((201, {"uuid": "x"}))) as server, tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp) / "miniapp-1.0.1.zip"
            build.write_bytes(b"PK\x05\x06" + b"\0" * 18)
            up_api.Client(server.url + "/api/v1", APP, REPO, JOB).publish("miniapp-url", "1.0.1", build)
            publish = server.calls[-1]
            self.assertEqual(publish["path"], f"/api/v1/admin/applications/{APP}/game-builds")
            self.assertIn(b'name="version"\r\n\r\n1.0.1', publish["body"])
            self.assertIn(b'filename="miniapp-1.0.1.zip"', publish["body"])
            self.assertNotIn(b'name="changelog"', publish["body"])
            self.assertNotIn(b'name="activate"', publish["body"])

    def test_the_file_is_streamed_with_an_exact_length(self) -> None:
        with MockServer(token_or((201, {}))) as server, tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp) / "miniapp-1.0.1.zip"
            content = os.urandom(300_000)
            build.write_bytes(content)
            with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("the file must not be read whole")):
                up_api.Client(server.url, APP, REPO, JOB).publish("miniapp-url", "1.0.1", build)
            publish = server.calls[-1]
            self.assertEqual(int(publish["headers"]["content-length"]), len(publish["body"]))
            self.assertNotIn("transfer-encoding", publish["headers"])
            boundary = publish["headers"]["content-type"].split("boundary=")[1]
            self.assertIn(content + f"\r\n--{boundary}--\r\n".encode(), publish["body"])
            self.assertTrue(publish["body"].endswith(f"--{boundary}--\r\n".encode()))

    def test_the_streamed_body_equals_the_in_memory_one(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "b.zip"
            path.write_bytes(b"abc" * 5000)
            with mock.patch("uuid.uuid4", return_value=mock.Mock(hex="fixed")):
                expected, content_type = ci_http.multipart({"version": "1.0.0"}, "file", "b.zip", path.read_bytes())
                with ci_http.MultipartFile({"version": "1.0.0"}, "file", path) as body:
                    streamed = b"".join(iter(lambda: body.read(1000), b""))
                    self.assertEqual(body.length, len(expected))
                    self.assertEqual(body.content_type, content_type)
            self.assertEqual(streamed, expected)

    def test_a_bad_file_name_never_asks_for_a_session(self) -> None:
        with MockServer(token_or((201, {}))) as server, tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "a b.zip"
            bad.write_bytes(b"x")
            with self.assertRaises(ci_http.ApiError):
                up_api.Client(server.url, APP, REPO, JOB).publish("miniapp-url", "1.0.1", bad)
            self.assertEqual(server.calls, [])

    def test_mode_refusals_are_readable(self) -> None:
        cases = {
            ("miniapp-url", "deploy_mode_gz"): "set to the GZ mode in Studio",
            ("miniapp-url", "game_build_unavailable"): "does not host URL mini-apps",
            ("miniapp", "deploy_mode_url"): "set to the URL mode in Studio",
        }
        for (kind, code), text in cases.items():
            with self.subTest(code), tempfile.TemporaryDirectory() as tmp:
                build = Path(tmp) / "b.zip"
                build.write_bytes(b"x")
                with MockServer(token_or((409, {"code": code, "message": "raw"}))) as server:
                    with self.assertRaisesRegex(ci_http.ApiError, text) as raised:
                        up_api.Client(server.url, APP, REPO, JOB).publish(kind, "1.0.1", build)
                self.assertEqual(raised.exception.status, 409)
                self.assertEqual(raised.exception.code, code)

    def test_other_refusals_keep_the_server_message_and_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp) / "b.zip"
            build.write_bytes(b"x")
            answer = (400, {"code": "game_build_missing_index", "message": "index.html is missing at the root of the zip"})
            with MockServer(token_or(answer)) as server:
                with self.assertRaisesRegex(ci_http.ApiError, "index.html is missing") as raised:
                    up_api.Client(server.url, APP, REPO, JOB).publish("miniapp-url", "1.0.1", build)
            self.assertEqual(raised.exception.code, "game_build_missing_index")

    def test_a_code_that_is_not_a_plain_word_is_dropped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp) / "b.zip"
            build.write_bytes(b"x")
            with MockServer(token_or((409, {"code": "x\x1b[31m", "message": "m"}))) as server:
                with self.assertRaises(ci_http.ApiError) as raised:
                    up_api.Client(server.url, APP, REPO, JOB).publish("miniapp-url", "1.0.1", build)
            self.assertEqual(raised.exception.code, "")


class SdkVersionPublishTest(LocalHttp):
    """The SDK version goes with a mini-app version only (story up/100)."""

    def publish(self, kind: str, sdk_version: str) -> bytes:
        with MockServer(token_or((201, {}))) as server, tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp) / "build.bin"
            build.write_bytes(b"x")
            manifest = Path(tmp) / "widgets.json"
            manifest.write_text("{}")
            up_api.Client(server.url, APP, REPO, JOB).publish(kind, "1.0.1", build, manifest, sdk_version=sdk_version)
            return server.calls[-1]["body"]

    def test_both_miniapp_kinds_send_the_sdk_version(self) -> None:
        for kind in ("miniapp", "miniapp-url"):
            with self.subTest(kind):
                self.assertIn(b'name="sdkVersion"\r\n\r\n0.27.0-beta.1\r\n', self.publish(kind, "0.27.0-beta.1"))

    def test_empty_invalid_or_other_kinds_send_nothing(self) -> None:
        self.assertNotIn(b"sdkVersion", self.publish("miniapp", ""))
        self.assertNotIn(b"sdkVersion", self.publish("plugin", "0.27.0"))
        self.assertNotIn(b"sdkVersion", self.publish("widgets", "0.27.0"))
        with mock.patch("builtins.print") as printed:
            self.assertNotIn(b"sdkVersion", self.publish("miniapp-url", "1.2\r\nx"))
        self.assertTrue(printed.call_args.args[0].startswith("::warning::"))

    def test_the_command_passes_the_option(self) -> None:
        with MockServer(token_or((201, {}))) as server, tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "miniapp.yaml"
            config.write_text(f"version: 2\nuuid: {APP}\nslug: atlas\nname: Atlas\nminiapp:\n  dir: miniapp\n  build: npm run build\n  out: dist\n")
            build = Path(tmp) / "miniapp-1.0.1.zip"
            build.write_bytes(b"x")
            env = {"UP_API_URL": server.url, "UP_REPOSITORY": REPO, "UP_JOB_TOKEN": JOB}
            with mock.patch.dict(os.environ, env), mock.patch("builtins.print"):
                code = up_api.main(["--config", str(config), "publish", "miniapp-url", "--version", "1.0.1", "--file", str(build), "--sdk-version", "0.27.0"])
            self.assertEqual(code, 0)
            self.assertIn(b'name="sdkVersion"\r\n\r\n0.27.0', server.calls[-1]["body"])


class HttpsOnlyTest(unittest.TestCase):
    def test_http_is_refused_by_default_and_allowed_by_the_flag(self) -> None:
        with unittest.mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("UP_CI_ALLOW_HTTP", None)
            for url in ("http://api.example/api/v1", "ftp://x", "//x", "file:///etc/passwd"):
                with self.subTest(url), self.assertRaises(ci_http.ApiError):
                    ci_http.check_url(url)
            with self.assertRaises(ci_http.ApiError):
                up_api.Client("http://api.example/api/v1", APP, REPO, JOB)
            ci_http.check_url("https://api.example/api/v1")
        with unittest.mock.patch.dict(os.environ, {"UP_CI_ALLOW_HTTP": "true"}):
            ci_http.check_url("http://127.0.0.1:1")
            with self.assertRaises(ci_http.ApiError):
                ci_http.check_url("ftp://x")


if __name__ == "__main__":
    unittest.main()


class ExtraCaTest(unittest.TestCase):
    """A local development CA is added to the system trust, never in place of it (UP_CI_EXTRA_CA_FILE)."""

    def test_the_default_context_is_used_without_the_variable(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("UP_CI_EXTRA_CA_FILE", None)
            context = ci_http._tls_context()
        self.assertTrue(context.verify_mode == ssl.CERT_REQUIRED)

    def test_a_missing_or_bad_file_is_an_api_error_not_a_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            bad = Path(directory) / "not-a-cert.pem"
            bad.write_text("this is not a certificate")
            for path in ("/nonexistent/ca.crt", str(bad)):
                with self.subTest(path), mock.patch.dict(os.environ, {"UP_CI_EXTRA_CA_FILE": path}):
                    with self.assertRaises(ci_http.ApiError) as raised:
                        ci_http._tls_context()
                    self.assertEqual(raised.exception.status, 0)

    def test_importing_the_module_never_reads_the_variable(self) -> None:
        import importlib

        with mock.patch.dict(os.environ, {"UP_CI_EXTRA_CA_FILE": "/nonexistent/ca.crt"}):
            importlib.reload(ci_http)  # would raise at import if the context were built there
