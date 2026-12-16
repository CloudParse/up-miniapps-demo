"""Calls of the deployment CI to the organisation API, authenticated with the token of the running job.

Environment (never arguments):
  UP_API_URL     base of the organisation API including /api/v1, e.g. https://api.<slug>.<domain>/api/v1 (an Actions secret
                 the platform writes)
  UP_JOB_TOKEN   the token Gitea made for this job (`gitea.token`): it dies with the job and only works for this repository
  UP_REPOSITORY  `owner/name` of this repository (`gitea.repository`)
The mini-app uuid comes from miniapp.yaml. The mini-app has no secret here: the platform checks, with Gitea, that the job token
belongs to a running job of the project repository of that mini-app, and answers with a short session.

Usage: up_api.py deploy-mode                      prints url or gz: the deployment mode chosen in Studio (story 095)
       up_api.py publish miniapp|plugin --version 1.2.3 --file <path>
       up_api.py publish miniapp-url --version 1.2.3 --file <zip of the built files>
       --sdk-version 0.27.0 (miniapp and miniapp-url only, optional): the SDK the build used, sent as the form field sdkVersion
       (story up/100). Empty sends nothing. An invalid value is left out with a warning: it never fails the publish. A backend
       without the field ignores it.
       up_api.py publish widgets --version 1.2.3 --file <widget bundle> --manifest <widgets.json>
       up_api.py deploy-component --version 1.2.3   (the image <registry>/<owner>/<repo>:1.2.3 is already pushed)
The deployment mode is set in Studio only, never in miniapp.yaml. `url`: the built files are hosted and the shell opens their address
(`miniapp-url`, POST .../game-builds). `gz`: one bundle the shell downloads and keeps for offline use (`miniapp`, POST .../artifacts). A
backend without the route (404) has no URL mode: gz.
The CI token may only read the mode, publish bundles, hosted builds, plugin and widget versions and roll out the component: nothing here
deletes. Retention is the server's (the organisation API keeps the newest 5 versions after each publish).
"""

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Any

import ci_http
import miniapp_config

KINDS = ("miniapp", "miniapp-url", "plugin", "widgets")
DEPLOY_MODES = ("url", "gz")
# Readable failures for the refusals of the deployment mode (stable codes of the organisation API).
MODE_REFUSALS = {
    "deploy_mode_gz": "the mini-app is set to the GZ mode in Studio: the build was made for the URL mode. Run the deployment again",
    "deploy_mode_url": "the mini-app is set to the URL mode in Studio: the build was made for the GZ mode. Run the deployment again",
    "game_build_unavailable": "this organisation does not host URL mini-apps: choose the GZ mode in Studio, then deploy again",
}
REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,38}/[A-Za-z0-9][A-Za-z0-9._-]{0,99}")


def _env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ci_http.ApiError(0, f"{name} is not set: the workflow passes it to this step")
    return value


class Client:
    def __init__(self, api_url: str, app_uuid: str, repository: str, job_token: str) -> None:
        ci_http.check_url(api_url)
        self.api = api_url.rstrip("/")
        miniapp_config.check_uuid(app_uuid)
        self.app_uuid = app_uuid
        if not REPOSITORY.fullmatch(repository):
            raise ci_http.ApiError(0, "UP_REPOSITORY must be owner/name")
        if not job_token or len(job_token) > 256:
            raise ci_http.ApiError(0, "UP_JOB_TOKEN is empty or too long")
        self._credentials = {"applicationUuid": app_uuid, "repository": repository, "jobToken": job_token}
        self._token = ""

    @classmethod
    def from_env(cls, app_uuid: str) -> "Client":
        return cls(_env("UP_API_URL"), app_uuid, _env("UP_REPOSITORY"), _env("UP_JOB_TOKEN"))

    def token(self) -> str:
        if not self._token:
            answer = ci_http.request_json("POST", f"{self.api}/ci/token", self._credentials)
            token = answer.get("token") if isinstance(answer, dict) else None
            if not token:
                raise ci_http.ApiError(0, "the token endpoint answered without a token")
            self._token = str(token)
        return self._token

    def deploy_mode(self) -> str:
        """The deployment mode chosen in Studio: url or gz. A backend without the route (404) predates the URL mode: gz.
        url where the organisation hosts no builds is an error: the publish would be refused."""
        url = f"{self.api}/admin/applications/{self.app_uuid}/deploy-mode"
        token = self.token()  # outside the try: a 404 of the token route is an error, never "gz"
        try:
            answer = ci_http.request_json("GET", url, token=token)
        except ci_http.ApiError as error:
            if error.status == 404:
                return "gz"
            raise
        mode = answer.get("deployMode") if isinstance(answer, dict) else None
        if mode not in DEPLOY_MODES:
            raise ci_http.ApiError(0, "the deployment mode answer is not url or gz")
        if mode == "url" and answer.get("hostingAvailable") is False:
            raise ci_http.ApiError(0, MODE_REFUSALS["game_build_unavailable"])
        return str(mode)

    def _publish_url(self, kind: str) -> str:
        if kind == "miniapp":
            return f"{self.api}/admin/applications/{self.app_uuid}/artifacts"
        if kind == "miniapp-url":
            return f"{self.api}/admin/applications/{self.app_uuid}/game-builds"
        section = {"plugin": "backoffice-plugin", "widgets": "widgets"}[kind]
        return f"{self.api}/admin/applications/{self.app_uuid}/{section}/artifacts"

    def publish(self, kind: str, version: str, file_path: Path, manifest_path: Path | None = None, sdk_version: str = "") -> Any:
        """Upload one bundle or hosted build with an empty changelog; a plugin or widget version becomes the active one, a hosted build
        is served at once. A refusal of the deployment mode becomes a readable error. A mini-app version carries the SDK version when
        it is given and valid."""
        miniapp_config.check_version(version)
        fields = {"version": version}
        if sdk_version and kind in ("miniapp", "miniapp-url"):
            if miniapp_config.SDK_VERSION.fullmatch(sdk_version):
                fields["sdkVersion"] = sdk_version
            else:
                print("::warning::the SDK version is not valid: this version is published without it")
        if kind in ("plugin", "widgets"):
            fields["activate"] = "true"
        if kind == "widgets":
            if manifest_path is None:
                raise ci_http.ApiError(0, "publishing widgets needs their manifest (--manifest)")
            fields["manifest"] = manifest_path.read_text(encoding="utf-8")
        try:
            # the body is checked (names, values) and the file opened before the session is asked for
            with ci_http.MultipartFile(fields, "file", file_path) as body:
                token = self.token()
                headers = {"Authorization": f"Bearer {token}", "Content-Type": body.content_type, "Accept": "application/json"}
                return ci_http.request("POST", self._publish_url(kind), headers=headers, body=body)
        except ci_http.ApiError as error:
            if error.code in MODE_REFUSALS:
                raise ci_http.ApiError(error.status, MODE_REFUSALS[error.code], error.code) from error
            raise

    def deploy_component(self, version: str) -> Any:
        """Ask the platform to deploy the pushed image: it sets the tag to `version` only when the registry holds it."""
        miniapp_config.check_version(version)
        url = f"{self.api}/admin/applications/{self.app_uuid}/custom-component/deploy"
        return ci_http.request_json("POST", url, {"tag": version}, token=self.token())


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default="miniapp.yaml")
    sub = parser.add_subparsers(dest="command", required=True)
    publish = sub.add_parser("publish")
    publish.add_argument("kind", choices=KINDS)
    publish.add_argument("--version", required=True)
    publish.add_argument("--file", required=True, type=Path)
    publish.add_argument("--manifest", type=Path)
    publish.add_argument("--sdk-version", default="")
    deploy = sub.add_parser("deploy-component")
    deploy.add_argument("--version", required=True)
    sub.add_parser("deploy-mode")
    args = parser.parse_args(argv)
    try:
        config = miniapp_config.load(Path(args.config))
        miniapp_config.validate(config)
        if args.command == "deploy-mode" and "miniapp" not in config:
            # fail closed before any call: the frontend workflow reads the mode only to build the miniapp section
            raise miniapp_config.ConfigError("miniapp.yaml has no `miniapp` section: there is no deployment mode to read")
        client = Client.from_env(str(config["uuid"]))
        if args.command == "deploy-mode":
            print(client.deploy_mode())
        elif args.command == "publish":
            client.publish(args.kind, args.version, args.file, args.manifest, args.sdk_version)
            print(f"published {args.kind} {args.version}")
        else:
            client.deploy_component(args.version)
            print(f"deployment of {args.version} started")
    except (ci_http.ApiError, miniapp_config.ConfigError, OSError) as error:
        print(f"up_api: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
