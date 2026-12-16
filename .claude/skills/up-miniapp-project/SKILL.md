---
name: up-miniapp-project
description: Start here for any change in this Up mini-app project. Where things run, the settings file miniapp.yaml, deployment, test users, how to add a feature, the checks and the mandatory review. Points to the mandatory skill up-miniapp-ci-contract (protected files, forbidden actions, CI rules), the security agent up-security-reviewer, and the deeper skills up-platform-guide, up-miniapp-frontend and up-miniapp-api.
---

# Up mini-app project

Read first:
1. `AGENTS.md` at the root.
2. The `AGENTS.md` of the folder you change: `miniapp/` (and `api/` or `plugin/` once they exist).

Those files are the rules. This skill is the short path through them.

State of this template (2026-12-09): it is the minimal base. It has `miniapp/` only: one empty home screen, no `api/`, no `plugin/`. The sections below that talk about `api/` or `plugin/` apply once the person asks for one. Then create the folder, add its section to `miniapp.yaml`, and follow `up-miniapp-api` (backend) or `docs/plugin.md` (plugin). The full example is the repository `up-miniapps-demo`. Do not add a backend or a plugin nobody asked for.

Deeper skills of this repository:
- `up-miniapp-ci-contract`: **mandatory for every change**. What the deployment CI relies on and must never change.
- `up-platform-guide`: questions about Up, roles, development, deployment, the web.
- `up-miniapp-frontend`: code in `miniapp/`.
- `up-miniapp-api`: code in `api/`.
- `up-miniapp-web-launcher`: the website display, the web host limits, the backend addresses.
- `up-miniapp-realtime`: a live feature over the WebSocket.

## Where things run

- The project runs in its Coder workspace.
- At each start, a workspace of a project that has an `api/` writes `api/.env` (gitignored). It holds `DATABASE_URL`, `CACHE_URL`, `CACHE_KEY_PREFIX`, `STORAGE_ENDPOINT`, `STORAGE_ACCESS_KEY`, `STORAGE_SECRET_KEY`, `STORAGE_BUCKET` and `HUB_PUBLIC_KEY_PATH`.
- Never print, log or commit those values.

Start:
1. `dev-tools/up-dev.sh start` from the root starts the parts that exist in the background: today the mini-app (Vite, 21515). With an `api/` it starts the API (0.0.0.0:21514) first, with a `plugin/` the plugin page (21516). Skill `up-miniapp-start`.
2. By hand instead: `cd miniapp && npm run dev` (and `cd api && uv run python -m app` first, when an `api/` exists).
3. Open the workspace app "Mini-app" (on the UP development page, never print this address: the page shows the app): `https://miniapp--<workspace>--<owner>--<organisation>.cloudparse.app` (private, after the Coder sign-in). Never give the port URL `https://21515--main--...`. It does not open the mini-app (checked 2026-11-23).

With an `api/`: `GET /api/v1/resources` (signed in) tells whether the database, the cache and the bucket answer.

## Settings of the mini-app (`miniapp.yaml`)

- `miniapp.yaml` sits at the root. This template holds it with placeholders. Its format is `miniapp.schema.json`.
- The platform writes it when it is missing. It never overwrites it.
- Identity fields: `uuid` and `slug`. Never change them.
- Display fields: `name`, `description`, `logo` (a `.webp` of the repository, or `null`), `darkTheme`, `deviceTypes`. The shell computes the card gradient from the logo. A `cardStyle` line of an older file is ignored: delete it.
- CI does not apply the display fields yet (2026-11-20). The Studio value is the one used. Change it in the Studio too, and keep both equal.
- `version: 2` adds the deployment sections. The platform reads them at each deploy.
  - `api`: `dir`, `port` (1024 or more), `healthPath`, `command`, `publicIngress`.
  - `services`: `postgres`, `cache`, `bucket`.
  - `miniapp`: `dir`, `build`, `out`.
  - `plugin`: `dir`, `build`, `out`, `file` (one `.js` or `.mjs` module).
- Example: the `miniapp.yaml` of the project root (placeholders and a comment on every line; the platform fills the identity values when the mini-app is created).
- Never put a secret or an environment variable in it.

## Deploying

- An admin of the organisation presses the Studio buttons "Déployer le backend", "Déployer le frontend", "Déployer le plugin" and "Déployer les widgets".
- Each button starts one workflow of `.gitea/workflows/`: `deploy-backend.yml`, `deploy-frontend.yml`, `deploy-plugin.yml`, `deploy-widgets.yml`. They run on the organisation's runner.
- The backend workflow builds `api/Dockerfile` with the port `api.port`.
- The frontend workflow reads the deployment mode chosen in Studio. URL: it publishes the files of `up-sdk build` as one zip, hosted at the mini-app's address. GZ: it publishes the `index.base64.gz` of `up-sdk build` as `miniapp-<version>.base64.gz`.
- The plugin workflow publishes the plugin module.
- The widgets workflow publishes the widget bundle and its manifest (`docs/widgets.md`).
- A workflow whose section is missing from `miniapp.yaml` does nothing and ends green. Never change or delete a workflow (`AGENTS.md` section 5.1).
- The platform picks the version: patch + 1.
- Never change `.gitea/`: only the maintainers of the template do.
- Details: `docs/deploy.md`.

## Users and tokens in development

- The DEV backend has 15 test users (`miniapp/src/dev/devHub.ts`).
- The simulator signs in as the user picked. It sends a real scoped token, so `get_current_user` works as in production.
- Every mini-app shares the DEV registration `0d0d0d0d-0000-4000-8000-000000000001` / `mock_secret`. These two values are the defaults of `api/configs/config.toml`.
- Never write real values in that file. Production sets `HUB_APP_UUID` and `HUB_CLIENT_SECRET` in the environment.

## Adding a feature

1. API (MVC, see `up-miniapp-api`). Pick the access level first: public, authenticated (`CurrentUserDep`) or admin (`require_admin`). Then:
   - schema in `api/app/schemas/`;
   - logic in `api/app/services/`;
   - provider in `api/app/api/deps.py`;
   - route in `api/app/api/routes/`;
   - mount the router in `api/app/api/router.py`;
   - one test per route.
2. Data:
   - PostgreSQL through `config.database.url`. Parameters only, never string-built SQL.
   - Cache: every key and channel starts with `config.cache.key_prefix`. The cache user can touch nothing else and cannot `SCAN` or `KEYS`.
   - Bucket: `config.storage.bucket` only.
3. Mini-app (see `up-miniapp-frontend`). UI text is French. Code is English. Then:
   - one service per resource in `miniapp/src/services/`, through the SDK client;
   - state in `miniapp/src/atoms/`;
   - screens in `miniapp/src/features/`.
4. A new setting: key in `api/configs/config.toml`, field in `api/app/core/config.py`, test in `api/tests/test_config.py`.
5. Studio plugin (the admin page, see `plugin/AGENTS.md` and `docs/plugin.md`). Admins use it to put data into the database: content, settings, moderation. An admin route usually comes with a plugin page. Then:
   - one service per resource in `plugin/src/services/`, through `miniappApi`, never `fetch`;
   - pages in `plugin/src/features/`, built with the SDK UI kit: a `Table` of the rows, a create/edit `Modal`, a delete action;
   - light Studio theme and Studio fonts (the SDK sets the tokens, the Studio gives the fonts): never a dark theme, never another font;
   - no `<form>` element and no `type="submit"` button: the Studio iframe is sandboxed without `allow-forms` and blocks the submission. Use `ModalActions submitType="button" onSubmit={handleSubmit}` and `type="button"` buttons. The development page has no sandbox and does not show this bug.

## Checks, then the review

```bash
# from the repository root
(cd api && uv lock --check && uv run ruff format . && uv run ruff check . && uv run mypy app tests && uv run pytest)
(cd miniapp && npm run check:write && npm run typecheck && npm run build)
(cd plugin && npm run check:write && npm run typecheck && npm run build)
```

Then:
1. Run the mandatory final review of `AGENTS.md` section 7 on the whole diff, including 7.5: every changed screen checked on a phone, a tablet and a large screen.
2. Check the frozen items of `up-miniapp-ci-contract`.
3. Launch the subagent `up-security-reviewer` on the whole diff (security double check).
4. Fix every finding. Report both reviews.
5. Commit with your own Gitea account. The repository belongs to the mini-app.
