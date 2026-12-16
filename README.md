# Up Mini-App Template

The minimal Up mini-app: a React mini-app on top of `@cloudparse/up-miniapps-sdk` with one empty home screen and one example widget (`miniapp/`). It has no backend and no Studio plugin. Every mini-app project of an organisation starts as a copy of it. It runs in the project's Coder workspace, against the organisation's DEV backend.

Claude Code builds from it: the skills of `.claude/skills/`, the guides of `docs/` and the SDK's own skill `up-miniapp-builder` and Storybook. When the idea needs a backend (`api/`) or an admin page (`plugin/`), Claude adds it (root `AGENTS.md`, "Adding a backend or a plugin").

The full demo (every SDK capability, a FastAPI `api/`, the Studio `plugin/`) is the repository `CloudParse/up/miniapps/up-miniapps-demo` (public mirror `CloudParse/up-miniapps-demo`). Use it as the reference when you add one of those parts.

Guide for beginners (install, run, ports, tests, build, deploy, common errors): [`miniapp/README.md`](miniapp/README.md).

Run the commands in [`SETUP.md`](SETUP.md) to get started, then read [`AGENTS.md`](AGENTS.md): it holds the architecture, the quick start, the conventions and the review checklist. Then read `miniapp/AGENTS.md`.

How it runs in Coder: [`docs/coder.md`](docs/coder.md).

Widgets of the Up home screen and the chat: [`docs/widgets.md`](docs/widgets.md).

How it goes to production (buttons in the platform, Gitea CI, everything configured in `miniapp.yaml`): [`docs/deploy.md`](docs/deploy.md).

The settings of the mini-app (name, description, logo, theme, devices) live in `miniapp.yaml` at the root of each project repository; [`miniapp.schema.json`](miniapp.schema.json) describes the format. See `SETUP.md`, "Settings of the mini-app".

Agent skills (Claude Code loads them on its own): `.claude/skills/`. The list is in `AGENTS.md`, section "Skills".

## Environment variables

The mini-app reads only `VITE_*` variables (`miniapp/.env.template`). Never put a secret in them: they are inlined into the public bundle. A backend added later reads its own variables (database, cache, bucket, Hub key) from `api/.env` in the workspace and from the platform in production (`docs/deploy.md`, `docs/coder.md`).

## What this template covers (2026-12-11)

| Area | Covered | Where |
| --- | --- | --- |
| SDK | `@cloudparse/up-miniapps-sdk` 0.22.0 pinned. Boot (`initialize`, context, insets), host language, browser bar colour, exit | `miniapp/src/App.tsx`, `miniapp/src/hooks/` |
| Widgets | One example widget, `<UpWidgets>`, build and publication | `docs/widgets.md`, `miniapp/src/widgets/` |
| UI kit | Button, Card, Badge, Input, Switch, Skeleton, Dialog, SegmentedControl, layout shell | `miniapp/src/components/` |
| Web launcher | Phone mock on a computer, fullscreen on a phone, web host limits with a clear message | `docs/web-launcher.md`, `miniapp/src/lib/errors.ts` |
| Coder | Workspace, project console (`up-dev`), one-command start `dev-tools/up-dev.sh start`, ports, `AGENTS.local.md` | `docs/coder.md`, `SETUP.md` |
| Deploy | `miniapp.yaml`, buttons in the Studio, Gitea CI | `docs/deploy.md`, `miniapp.yaml` |
| Deployment modes | URL (default for new mini-apps, hosted files, any size, needs the network) or GZ (one bundle kept on the phone, small offline apps), chosen in Studio and read by the CI. URL needs SDK 0.26.0 | `docs/deploy.md` "Deployment modes", `.gitea/workflows/deploy-frontend.yml` |
| Agent skills | Project, start, CI contract, platform guide, frontend, API (for adding a backend), web launcher, realtime, security reviewer. Welcome message at each `claude` start | `.claude/skills/`, `.claude/agents/` |

Not here, on purpose (see the demo repository): the other SDK capabilities (map, journeys, QR codes, realtime, storage, payment, account), `api/`, `plugin/`.

## Dependency versions (audit: 2026-11-23, unchanged by the minimal base)

| Package | Version |
| --- | --- |
| `@cloudparse/up-miniapps-sdk` | 0.22.0 |
| react, react-dom | 19.3.1 |
| vite, tailwindcss, typescript | 8.3.8, 4.3.5, 7.0.2 |
| maplibre-gl, jotai, lucide-react, biome | 6.19.0, 3.0.2, 1.78.0, 2.6.8 |
| CI | `CloudParse/devops/ci-templates` v2.5.0 |
