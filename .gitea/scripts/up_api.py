"""Calls of the deployment CI to the organisation API, authenticated with the token of the running job.

Environment (never arguments):
  UP_API_URL     base of the organisation API including /api/v1, e.g. https://api.<slug>.<domain>/api/v1 (an Actions secret
                 the platform writes)
  UP_JOB_TOKEN   the token Gitea made for this job (`gitea.token`): it dies with the job and only works for this repository
  UP_REPOSITORY  `owner/name` of this repository (`gitea.repository`)
The mini-app uuid comes from miniapp.yaml. The mini-app has no secret here: the platform checks, with Gitea, that the job token
belongs to a running job of the project repository of that mini-app, and answers with a short session.

Usage: up_api.py publish miniapp|plugin --version 1.2.3 --file <path>
       up_api.py publish widgets --version 1.2.3 --file <widget bundle> --manifest <widgets.json>
       up_api.py deploy-component --version 1.2.3   (the image <registry>/<owner>/<repo>:1.2.3 is already pushed)
The CI token may only publish bundles, plugin and widget versions and roll out the component: nothing here deletes. Retention is the
server's (the organisation API keeps the newest 5 versions after each publish).
"""

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Any

import ci_http
import miniapp_config

KINDS = ("miniapp", "plugin", "widgets")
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

    def _publish_url(self, kind: str) -> str:
        if kind == "miniapp":
            return f"{self.api}/admin/applications/{self.app_uuid}/artifacts"
        section = {"plugin": "backoffice-plugin", "widgets": "widgets"}[kind]
        return f"{self.api}/admin/applications/{self.app_uuid}/{section}/artifacts"

    def publish(self, kind: str, version: str, file_path: Path, manifest_path: Path | None = None) -> Any:
        """Upload one bundle with an empty changelog; a plugin or widget version becomes the active one."""
        miniapp_config.check_version(version)
        fields = {"version": version}
        if kind in ("plugin", "widgets"):
            fields["activate"] = "true"
        if kind == "widgets":
            if manifest_path is None:
                raise ci_http.ApiError(0, "publishing widgets needs their manifest (--manifest)")
            fields["manifest"] = manifest_path.read_text(encoding="utf-8")
        body, content_type = ci_http.multipart(fields, "file", file_path.name, file_path.read_bytes())
        headers = {"Authorization": f"Bearer {self.token()}", "Content-Type": content_type, "Accept": "application/json"}
        return ci_http.request("POST", self._publish_url(kind), headers=headers, body=body)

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
    deploy = sub.add_parser("deploy-component")
    deploy.add_argument("--version", required=True)
    args = parser.parse_args(argv)
    try:
        config = miniapp_config.load(Path(args.config))
        miniapp_config.validate(config)
        client = Client.from_env(str(config["uuid"]))
        if args.command == "publish":
            client.publish(args.kind, args.version, args.file, args.manifest)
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
