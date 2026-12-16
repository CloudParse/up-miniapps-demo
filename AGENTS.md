# AGENTS.md: Up Mini-App Template

Entry point for every agent and student working in this repository. Read it fully before changing anything, then read `miniapp/AGENTS.md`.

Code, comments, docs and commit messages are written in English. The UI text of `miniapp/` is French.

## 1. Purpose

This repository is the **minimal template** for an Up mini-app: a web app that runs inside the Up mobile app (the "shell"). Every mini-app project of an organisation starts as a copy of it (its own repository on the organisation's Gitea, its own Coder workspace per member).

It contains the mini-app only: `miniapp/` holds one empty home screen and one example widget (`welcome`, `docs/widgets.md`) on top of `@cloudparse/up-miniapps-sdk`. It has no backend (`api/`) and no Studio plugin (`plugin/`). You build exactly what the person asks for, starting from this empty screen.

Claude Code has what it needs to build well: the skills of `.claude/skills/`, the SDK's own skill `up-miniapp-builder`, the guides of `docs/`, and the UI kit of `miniapp/src/components/ui/`.

The full demo (every SDK capability, a FastAPI `api/`, the Studio `plugin/`, the project console) is not in this repository. It lives in the repository `CloudParse/up/miniapps/up-miniapps-demo` (public mirror `CloudParse/up-miniapps-demo` on GitHub). Its content is the same as this template had before 2026-12-09 (commit `c8560f0`).

Where it lives:
- GitLab `CloudParse/up/miniapps/up-miniapps-template` is the source.
- The manual CI job `github-mirror` (`.gitlab-ci.yml`) pushes `main` to the public GitHub mirror.

## 2. Architecture

The project runs in its **Coder workspace** (`docs/coder.md`). The mini-app runs there and uses the organisation's DEV environment: its backend (the "Hub", with test users).

```text
Browser ──Coder app "Mini-app" (private)──▶ miniapp/ (Vite, 21515) ──/hub/ proxy──▶ DEV Hub (sign in as a test user, development only)
```

In production the Up shell (the phone app) hosts the mini-app:

```text
Up shell (phone) ──hosts the mini-app in a WebView; the SDK bridge talks to it──▶ miniapp/ (React + SDK)
```

1. The shell loads `miniapp/` (the single `dist/index.html` built by `up-sdk build`). In a browser, `SDKProvider` mounts the SDK simulator instead.
2. The mini-app reads its context (user, language, insets) from the SDK.
3. When a backend exists (it does not yet), the mini-app calls it through the SDK (`createApiService`). The URL comes from the shell (`env.backendUrl`, registered on the Hub). In development it comes from `VITE_BACKEND_URL`.

| Path | Role |
| --- | --- |
| `miniapp/` | Mini-app. React + Jotai + Tailwind on top of `@cloudparse/up-miniapps-sdk`. Instructions: `miniapp/AGENTS.md`. |
| `docs/` | `coder.md` (the Coder workspace), `deploy.md` (production deployment), `widgets.md` (the widgets of the home screen and the chat), `web-launcher.md` (the Up website), `realtime.md` and `plugin.md` (guides for a backend with live push and for a plugin, read them when you add one). |
| `SETUP.md` | The commands, in order. |
| `miniapp.yaml` | The settings of the mini-app: identity and display (name, description, logo, theme, devices) and the deployment sections. It holds the `miniapp` and `widgets` sections. The platform replaces the identity and display values once, at creation, and never rewrites the file afterwards. |
| `miniapp.schema.json` | The format of `miniapp.yaml` (versions 1 and 2). |
| `.gitea/workflows/` | `deploy-backend.yml`, `deploy-frontend.yml` (the mini-app, in the URL or GZ mode chosen in Studio), `deploy-plugin.yml` and `deploy-widgets.yml`, started by the platform (`workflow_dispatch`, input `version`), run on the organisation's runner `up-ci`. A workflow whose section is absent from `miniapp.yaml` ends successfully and builds nothing. |
| `.gitea/scripts/` | The CI scripts (standard library Python and one shell script) and their tests: run `.gitea/scripts/check.sh`. |
| `.gitlab-ci.yml` | One manual job, `github-mirror`: pushes `main` to GitHub. |
| `dev-tools/` | `up-dev.sh` (start, stop, status and logs of the parts that exist), the project console, the Host guard and their tests. |

The repository root is **not** an application: no code lives there, only the documentation, `miniapp.yaml`, its schema, the CI files (`.gitlab-ci.yml`, `.gitea/`).

### Skills

The project ships agent skills in `.claude/skills/` and one review agent in `.claude/agents/`. Claude Code loads them on its own. Another agent reads the `SKILL.md` it needs.

| Skill | Use it for |
| --- | --- |
| `.claude/skills/up-miniapp-project/` | Any change in this repository: how the project is built, run, checked and reviewed. Start here. |
| `.claude/skills/up-miniapp-start/` | Start, stop, restart or check the mini-app with one command (`dev-tools/up-dev.sh`). |
| `.claude/skills/up-miniapp-ci-contract/` | **Mandatory for every change.** The protected files, the forbidden actions, and what the deployment CI relies on. Breaking one rule makes the mini-app impossible to deploy. |
| `.claude/skills/up-platform-guide/` | Questions about Up: what it is, roles and permissions, development in Coder, deployment from the Studio of `up.cloudparse.fr`, the web via `deviceTypes`, common problems. |
| `.claude/skills/up-miniapp-frontend/` | Code in `miniapp/`: Jotai state, services, components, styling, WebView rules, frontend security. |
| `.claude/skills/up-miniapp-web-launcher/` | How the Up website shows the mini-app: phone mock on a computer, fullscreen on a phone, what the web host supports. |
| `.claude/skills/up-miniapp-realtime/` | A live feature, once a backend exists: the API pushes over `/api/v1/ws`, the mini-app listens with `createWsService`. |
| `.claude/skills/up-miniapp-api/` | Adding or changing a backend `api/`: MVC by default, Hub tokens, access levels, secrets, errors, data, tests, Dockerfile. |

| Agent | Use it for |
| --- | --- |
| `.claude/agents/up-security-reviewer.md` | Independent, read-only security review of the whole diff. The last step of every task (section 7.4). |

The SDK's own Claude Code plugin adds the skill `up-miniapp-builder` (SDK signatures and mini-app UI rules).

Each time `claude` starts, the hook `.claude/hooks/welcome.py` (SessionStart, `startup` only) shows a welcome message. It explains that the project holds the mini-app only and asks "What do you want to build for Up?". Claude gets the same text. It plans a first message that describes something to build, and does a concrete task or question directly. Its test: `python3 .claude/hooks/welcome_test.py`.

### Adding a backend or a plugin

This template has neither. Add one only when the person asks for it.
- **Backend (`api/`)**: create `api/` (FastAPI, Python 3.14, `uv`), add the section `api` (and `services` if it needs a database, a cache or a bucket) to `miniapp.yaml`, and follow the skill `up-miniapp-api` and `docs/deploy.md`. Take the structure from the demo repository `up-miniapps-demo` (`api/`, `api/AGENTS.md`, `api/Dockerfile`). A mini-app that has no backend does not need one for local state: use the SDK storage.
- **Plugin (`plugin/`)**: create `plugin/` (React + `@cloudparse/up-backoffice-sdk`, one ES module), add the section `plugin` to `miniapp.yaml`, and follow `docs/plugin.md` and `docs/deploy.md`. An admin route in `api/` usually comes with a plugin page.
- `dev-tools/up-dev.sh` already knows `api`, `miniapp` and `plugin` and starts the ones that exist. The checks of an added part are in the skill `up-miniapp-project`.

Sub-project specifics live in `miniapp/AGENTS.md`. When it conflicts with this file, the sub-project file wins for its own folder.

## 3. Quick start

The full list is in `SETUP.md`. The workspace already cloned the project and installed the dependencies.

**Agents: the user asks to start the project ("start everything", "démarre tout")? Run `dev-tools/up-dev.sh start` from the repository root at once.** Do not explore the project first. The same applies to a restart or a status check.

`up-dev.sh` starts the mini-app in the background, installs the missing dependencies, waits until it answers and prints the address to give the user. Details, the other commands (`status`, `logs`, `restart`, `stop`) and what to do on a failure: skill `up-miniapp-start`.

By hand: `cd miniapp && npm run dev`.

Then open the app "Mini-app" of the workspace in the Coder dashboard (port `21515`). The simulator connects as the first test user (change it with "Connected as" in the simulator panel). The button opens `https://miniapp--<workspace>--<owner>--<organisation>.cloudparse.app`. The port URL `https://21515--main--<workspace>--<owner>--<organisation>.cloudparse.app` does not open the mini-app (checked 2026-11-23). Use the button address only. See `docs/coder.md`.

Ports:
- `21515`: the Vite dev server of `miniapp/`, bound to `0.0.0.0`. It answers 403 to any Host header that is not the Coder port URL, the host of the dashboard button, `DEV_ALLOWED_HOSTS` or a loopback name, IP addresses included (`dev-tools/hostGuard.ts`).
- `21514` (API) and `21516` (plugin development page) are reserved for the `api/` and `plugin/` you may add.
- Before adding a port anywhere, check it does not clash with another project.

### Production deployment

`miniapp.yaml` (`version: 2`) configures the deployment. This template holds the `miniapp` and `widgets` sections. A backend adds `api` (dir, port, healthPath, command, publicIngress) and `services` (postgres, cache, bucket), a plugin adds `plugin`. The platform's buttons (backend, frontend, plugin, widgets) start one Gitea workflow each. A workflow whose section is absent from `miniapp.yaml` ends successfully with a notice and builds nothing (`miniapp_config.py plan`). Developers never change or delete the workflows and scripts (section 5.1). The rules below are for the maintainers of the template:
- The workflows and scripts only read secrets from the environment (`UP_API_URL`, `REGISTRY_USER`, `REGISTRY_TOKEN`, and the token of the running job, `UP_JOB_TOKEN`, with `UP_REPOSITORY`), never from arguments, and never print them. Only the steps that need a secret reference it. Build commands run through `run-build.sh` with `env -i`. That is hygiene, not a boundary: a writer of the repository controls the CI and can read its secrets (`docs/deploy.md`, "Security model"). The real limits are the platform's: a session of 15 minutes for one mini-app, bought with the token of the running job, and no delete right.
- The version comes from the platform (workflow input); a workflow never invents one. It is checked as a strict semver in the first step of every workflow, in `bundle.py` and in `up_api.py`.
- An invalid `miniapp.yaml` fails the run (fail closed). Only an absent section skips. The parser refuses control characters, quoted keys, unknown keys and escapes.
- The backend workflow has two jobs. `build` ends with Kaniko, which replaces the file system of the runner container (an Alpine final stage has no `bash`): nothing runs after it in that job. `release`, a separate job that needs `build` and runs only when it built, makes the last call: `POST .../custom-component/deploy` with `{"tag": "<version>"}`, after the image push. `build` holds `REGISTRY_*`, `release` holds `UP_*`; a test checks both. The frontend, plugin and widgets workflows stay single-job: they do not use Kaniko.
- Retention is the platform's: the organisation API keeps the 5 newest bundles, plugin versions and widget versions after each publish, the super API keeps the image the component runs and the 2 newest. The CI session (15 minutes, `/ci/token`, bought with the token of the running job) has no delete right: it calls only token, publish and component deploy. The registry account (`REGISTRY_TOKEN`) is per mini-app, in the Gitea organisation of this mini-app, with the right on packages only: it can push and delete packages there, and nowhere else. No workflow, script or test file of this template deletes anything (a test enforces it).
- The runner environment `CI_REGISTRY_HOST` (required, no fallback) and `CI_REGISTRY_INSECURE` (the only source of the insecure mode) are read by the image build. `CI_GITEA_URL` is the clone address; the Gitea server URL is its only fallback.
- The plugin is one ES module (`.js` or `.mjs`): the organisation API refuses anything else.
- The schema, `miniapp_config.py` and the root `miniapp.yaml` change together; `.gitea/scripts/tests/test_miniapp_config.py` checks that the validator and the schema agree.
- The runner has no Docker daemon, no PyYAML: standard library only, Kaniko for images. The tests need PyYAML and jsonschema (`check.sh` installs them with `uv`) and fail without them.

### Where things are

- Every path in the `AGENTS.md` files is relative to the repository root.
- The absolute paths of this workspace are in `AGENTS.local.md` (the repository root and `miniapp/`; `CLAUDE.local.md` only points to it, so every agent reads the same notes). The workspace setup script `up-project-setup` writes them. They are git-ignored (`AGENTS.local.md`, `CLAUDE.local.md`): never commit them, never copy an absolute path into a file of the repository.
- Dev servers: `dev-tools/up-dev.sh` (start, stop, status and logs of the parts that exist; check it with `shellcheck`). In a Coder workspace, a person starts them from the project console (`dev-tools/console/`, command `up-dev`, `docs/coder.md`, "The project console"): a small Node supervisor with a web page, no dependency, tested by `npm test` in `miniapp/`.
- Dev helper: `dev-tools/hostGuard.ts` (Host check of the two Vite dev servers and of the console), tested by `npm test` in `miniapp/`.
- A Coder workspace is capped at 2 CPU cores and 4 GiB of memory in total (`docs/coder.md`, "Memory and CPU"): do not start more than the task needs, and never add a dev server that stays idle at hundreds of MiB.
- Code: `miniapp/src/`. Docs: `docs/`. Deployment settings: `miniapp.yaml`.

## 4. General conventions

- **Small, single-purpose units.** A file, function or component does one thing. Split before it grows, not after.
- **Explicit names.** `fetchGreeting`, not `getData`. No abbreviations a newcomer would have to guess.
- **Typed everywhere.** TypeScript `strict` and Python `mypy --strict`; never `any` (use `unknown` and narrow).
- **One source of truth.** No duplicated logic, constants or types. Configuration is centralised (`miniapp/src/config/env.ts`).
- **No speculative code.** No unused parameters, dead code, "just in case" abstractions or dependencies you do not use. Add a layer when a second use case needs it.
- **Comments explain why**, never what. A comment that restates the code is deleted.
- **Wire format.** JSON keys are `camelCase`; everything else (Python, env vars, TOML keys, query strings) is `snake_case`.
- **Errors are handled, never swallowed.** Log the cause server-side; show the user a safe message and a retry path.
- **Tests ship with the code.** Every backend route has a test; every frontend rule that can regress is covered by the linter or the type checker.

## 5. Security rules

- **No secret in the repository**, ever: not in code, config, scripts, logs or test names. Secrets come from the environment (`.env` files, gitignored). Mark them `SecretStr` so they never print.
- **Anything in `miniapp/` is public.** `VITE_*` variables are inlined into the bundle: never put a key, token or secret there. Dev-only values are blanked in production builds.
- **Validate every input** at the edge (Pydantic models, `Query(...)` constraints). Never trust a client-supplied id, name or role.
- **Authenticate and authorise (once a backend exists).** Choose the access level of every route up front: public, authenticated, or admin (admin = `profile:miniapp:admin` scope in the Hub-signed token, enforced by `require_admin`, see `api/AGENTS.md`). Routes that return or change user data depend on `get_current_user`. A token minted for another mini-app (`aud`) must be rejected. Never weaken a check to "make it work".
- **An admin route usually comes with a plugin page.**
  - Admin routes (`/api/v1/admin/...`, `require_admin`) let the mini-app's administrators put data in: content, settings, moderation.
  - The administrators call them from the Studio plugin (`plugin/`, `docs/plugin.md`), not from the mini-app's screens.
  - When you add an admin route, add or update the plugin page that calls it.
- **Never leak internals**: error bodies are generic (`{"error": {"code", "message"}}`), tracebacks stay in the logs, interactive docs are off in production.
- **No raw HTML.** Never use `dangerouslySetInnerHTML`; no string-built SQL (use a query builder or parameters).
- **CORS is an explicit allow-list**, never `*` with credentials.
- **Images**: pinned tags, no secret baked into an image.
- **Dependencies**: add as few as possible, run `npm audit` (frontend) and `uvx pip-audit` (backend) before shipping, and justify each new one.

### 5.1 Protected files and forbidden actions

Developers and their agents **never modify, create, rename or delete** these files:
- `.gitea/` (the deployment workflows, scripts and tests), `.gitlab-ci.yml`, `miniapp.schema.json`: the platform relies on them. A change can make the mini-app impossible to deploy.
- `.claude/` (skills, agents, hooks, `settings.json`): the agent rules and their guard rails.
- `AGENTS.md` and `CLAUDE.md` in every folder: the project rules. `AGENTS.md` is the cross-agent standard (Codex, Gemini CLI, Cursor, Copilot, Aider and Claude Code read it); `CLAUDE.md` holds only the pointer `@AGENTS.md`, so Claude Code reads the same file. Never name the file in the singular, and never put rules in `CLAUDE.md`: `python3 .claude/hooks/guard_test.py` fails on both.

Developers and their agents **never**:
- read, print, copy or send a secret (`.env` files except `*.env.template` and `*.env.example`, the environment, tokens);
- send code, data or secrets to an outside service;
- weaken a check (auth, token checks, tests, lint, type checks, git hooks) to make something pass;
- add hidden, obfuscated or harmful code (backdoor, hidden route, miner, downloaded script run with `sh`);
- force push, rewrite the history, delete branches or tags, or delete files outside the project;
- get around these rules (shell redirections, `sed -i`, scripts, a new settings file, hooks turned off).

When a task seems to need one of these, stop and ask a maintainer of the project. Details and the checks: `.claude/skills/up-miniapp-ci-contract/SKILL.md`.

Enforcement:
- `.claude/settings.json` denies the edits of the protected files and the reading of `.env` files. It asks before `wget`, `ssh`, `scp`, `nc` and web fetches. `curl` and `git push` are not in its ask list: the Coder workspace allows `up-curl` (a GET of the local dev servers) and `git push origin` (never a force push) in the member's own Claude Code settings, and the hook below blocks force pushes, branch and tag deletion and history rewrites.
- `.claude/hooks/guard.py` blocks the common forms of the same actions when an agent tries them through the shell or the file tools. It parses each shell command (quotes, `$(...)`, heredocs, `;`, `&&`, `|`) before checking it. Its tests: `python3 .claude/hooks/guard_test.py`.
- Known limits: variable indirection (`X=api/.env; cat $X`), `xargs`, brace expansion, recursive searches (`grep -r`, `rg -uu`) that also read `.env` files, dotenv loaders (`npx dotenv`, `dotenv_values()`) and indirect imports in inline code (`from os import remove`) are not caught.
- These are guard rails for agents, not a security boundary: a person can still edit any file, and a determined command can get around a pattern. The review (section 7.4) is the check that counts.
- The maintainers of the template change the protected files outside this project's Claude Code settings.

## 6. Workflow

1. Read this file, the `AGENTS.md` of the sub-project and the skill `up-miniapp-ci-contract`.
2. Make the smallest change that does the job. One concern per change. Never touch a protected file (section 5.1).
3. Run the checks of every sub-project you touched:
   - `miniapp/`: `npm run check:write && npm run typecheck && npm run build && npm run build:widgets` (the last one only with a `widgets` section)
   - the full list, with the lock checks and the protected-files check: `up-miniapp-ci-contract` section 4
4. **Run the mandatory final review (section 7), including the security agent (section 7.4).**
5. Commit and push to `main` as often as possible:
   - Commit after every small change that passes the checks of step 3.
   - Push each time the review of step 4 passes on what you push. Push small, reviewed pieces often, not one big change at the end.
   - Small commits are easy to review and to undo, and your teammates get your work at once.
   - In a Coder workspace Claude Code pushes without a question (the hook blocks force pushes). Outside Coder it asks, as for any command that is not allowed. Never force push (section 5.1).
6. Only then call the task done.

## 7. Mandatory final review

A task is **not finished** until this review has been done on the whole diff and every finding is fixed. It is a step of the workflow, not an option, and it applies to every feature, fix and refactor. Run it as a separate pass, ideally with a fresh reader (another agent or person) rather than the author alone.

### 7.1 Security

- [ ] No hardcoded secret, key, token or password; nothing sensitive in logs or error bodies.
- [ ] Environment variables handled through the central config; secrets typed as secret.
- [ ] Every user input validated; client-supplied ids never trusted.
- [ ] Authentication and authorisation present on every route that needs them; tokens verified for algorithm, expiry and audience.
- [ ] Endpoints protected; data exposure limited to what the caller needs.
- [ ] Errors do not leak internals.
- [ ] New dependencies justified and audited.
- [ ] Images: pinned tags, no secret in images.
- [ ] Frontend: no secret in the bundle, no raw HTML injection, no unsafe URL handling.

### 7.2 Clean architecture

- [ ] Clear separation of responsibilities; each module has one reason to change.
- [ ] Frontend: no monolithic component. Screens compose small components; state lives in atoms, requests in services, mapping at the service boundary. Reusable pieces are extracted.
- [ ] No duplication; dependencies between modules are one-directional.
- [ ] The structure stays simple and consistent with the conventions of the sub-project.

### 7.3 Readable, professional code

- [ ] Explicit names; short functions and components.
- [ ] Types present and meaningful.
- [ ] No dead code, no hacks, no leftover debug output.
- [ ] Consistent error handling.
- [ ] Comments only where they add real value.
- [ ] Python/FastAPI and frontend conventions respected; the repository stays coherent.
- [ ] Lint, type check, tests and build all green.

### 7.4 Deployment contract and security double check

- [ ] No protected file changed and no forbidden action (section 5.1, `up-miniapp-ci-contract` sections 1 and 2).
- [ ] Every rule of section 3 of `.claude/skills/up-miniapp-ci-contract/SKILL.md` still holds (the deployment CI can still build and publish).
- [ ] The subagent `up-security-reviewer` (`.claude/agents/up-security-reviewer.md`) was launched on the whole diff, after sections 7.1 to 7.3 and 7.5. Without Claude Code, follow that file as a separate pass.
- [ ] Every Blocking finding is fixed and the checks ran again. Should fix findings are fixed or explained.

### 7.5 Responsive display

Applies to every change to the screens of `miniapp/` (and of `plugin/` when one exists).

- [ ] `miniapp/`: each changed screen was checked in the simulator on two phones (Pixel 10, iPhone 16) and two tablets (Galaxy Tab S9, iPad Air).
- [ ] `miniapp/`: each changed screen was checked on a large screen. Reason: the Up website shows the app fullscreen on any touch screen, at any width. To check it, add `?frame=0` to the mini-app address in development and open a browser window at least 1280 px wide. The simulator then draws no phone mock. The app fills the window between the simulated status bar and navigation bar. Turn the bars off in the Simulation Controls to see the whole window. Production ignores `?frame=0`.
- [ ] Nothing overflows, is cut off or scrolls sideways at any of these sizes. Text stays readable. Buttons stay reachable.
- [ ] Layout heights use `h-full` or `100%`. Never `100vh`, `100dvh` or `h-screen`.
- [ ] The default display on the Up website is kept:
  - A computer shows the mini-app inside the phone mock.
  - A phone, a tablet or a window narrower than 600 px shows it fullscreen, with no mock.
  - The Up app never shows a mock.
  - `renderAs` is never set on `<SDKProvider>` unless the mini-app owner asks for it.

Report the result of the review (findings and fixes), with the security agent's verdict, before declaring the work done.

