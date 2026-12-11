# SETUP

How to run your mini-app project in its Coder workspace. How it works and its limits: `docs/coder.md`.

## What the platform did for you

When an admin of your organisation created the mini-app and added you to it:

- the organisation's Gitea got your project's repository, a copy of this template, named `<organisation>-<mini-app>-<4 characters>`;
- after your first sign-in to your organisation's Coder (`https://coder.<organisation>.<domain>`), you got a workspace named after the mini-app.

At every start, that workspace:

1. clones the repository into `~/<repository>`, once;
2. writes `api/.env` (never commit it) when the project has an `api/`, with your mini-app's own DEV database, cache and bucket (`DATABASE_URL`, `CACHE_URL`, `CACHE_KEY_PREFIX`, `STORAGE_ENDPOINT`, `STORAGE_ACCESS_KEY`, `STORAGE_SECRET_KEY`, `STORAGE_BUCKET`: the names production gives too, table in `README.md`), and the DEV backend's public key (`HUB_PUBLIC_KEY_PATH`);
3. installs the dependencies of `miniapp/` (`npm ci`), and of `api/` (`uv sync`) and `plugin/` if the project has them;
4. installs the SDK's Claude Code plugin.

The repository also got `miniapp.yaml` at its root (see "Settings of the mini-app" below).

Nothing to configure. If a step failed (a warning in the workspace's startup log), run it again from a terminal: `up-project-setup`.

## Start the project from the console (Coder workspace)

In the workspace page of Coder, press **Console du projet** (or type `up-dev` in a terminal). One page starts, stops and restarts the mini-app (and the API and plugin when the project has them), shows their logs and previews, and reloads them when you save a file. Details: `docs/coder.md`, section "The project console". The workspace has 2 CPU cores and 4 GiB of memory: start only what you need.

## Start everything in one command

From the root of the project:

```bash
dev-tools/up-dev.sh start
```

`up-dev.sh` does this:
- starts the mini-app (21515) in the background, and the API (21514) and plugin (21516) when the project has them;
- installs the missing dependencies;
- waits until each part answers;
- prints the address to open for each part.

Other commands:
- `dev-tools/up-dev.sh status` shows what runs. `dev-tools/up-dev.sh logs api` shows the log of a part. `dev-tools/up-dev.sh stop` stops everything.
- Logs are in `.up-dev/` (git-ignored).

Or ask Claude Code: "start everything" ("démarre tout"). The project skill `up-miniapp-start` makes it run this script at once and give you the addresses.

Section 1 below starts the mini-app by hand. Use them to see the logs live.

## 1. Mini-app

```bash
cd ~/<repository>/miniapp
npm run dev
```

## 2. See it live

In the Coder dashboard, open the app **Mini-app** of your workspace (port 21515). The SDK simulator connects as the first test user at once. To change user, use "Connected as" in the simulator panel. Every save reloads the page.

The button opens `https://miniapp--<workspace>--<owner>--<organisation>.cloudparse.app`. It opens only for you, after the Coder sign-in. The port URL `https://21515--main--<workspace>--<owner>--<organisation>.cloudparse.app` does not open the mini-app (checked 2026-11-23). Use the button address only.

## 3. Deploy to production

`miniapp.yaml` is a deployable `version: 2` file with the `miniapp` and `widgets` sections. Commit, push, then press **Déployer le frontend** and **Déployer les widgets** in the platform. When you add an `api/` or a `plugin/`, add its section to `miniapp.yaml` and press **Déployer le backend** or **Déployer le plugin**. A part with no section has nothing to deploy: its workflow ends green and builds nothing. 

## 4. Start Claude Code

Claude Code is ready in the workspace:
- The workspace image ships Claude Code.
- `up-project-setup` installs the SDK's Claude Code plugin (`up-miniapps-sdk`, not a Studio plugin).
- The project rules (`CLAUDE.md`, `AGENTS.md`, `.claude/`) come with the repository.

The workspace has already set up Claude Code for you, so it asks no question: the theme is chosen, the project folder is trusted, the update, telemetry and survey prompts are off, and the permissions are ready. It commits, pushes to `origin` (never forced), pulls, runs your tests and the project's commands, and reads the local dev servers with `up-curl` without asking. It still asks before it adds a dependency, deletes history or uses the web. The full list, with the reason of each line, is in `docs/coder.md`, section "Claude Code in the workspace: what it does without asking". These lists are guard rails, not a security boundary.

The one thing you do once is to sign in with your own Anthropic account: run `claude auth login` in a terminal (or `/login` inside Claude Code), choose the account type, open the address it prints in your own browser (the workspace has no browser) and paste the code back. The sign-in stays in `~/.claude` of your home volume.

Your own settings in `~/.claude/settings.json` are kept. To stop the workspace from touching them, create the empty file `~/.claude/up-config.off`.

Start it from the root of the project, so it loads `CLAUDE.md`, which holds only the pointer `@AGENTS.md`. `AGENTS.md` is the instructions file of the project, read natively by other agents too (Codex, Gemini CLI, Cursor, Copilot, Aider). The workspace setup script (`up-project-setup`) also writes `AGENTS.local.md` (root, `api/`, `miniapp/`, plus a `CLAUDE.local.md` that points to it) with the absolute paths of your workspace. Git ignores them.

```bash
cd ~/<repository>
claude
```

Each time you start `claude`, it shows a welcome message (`.claude/hooks/welcome.py`):
- `miniapp/`: the mini-app, shown inside the Up phone app and, when `deviceTypes` allows it, on the Up website. It starts as one empty screen;
- no backend and no plugin yet: ask Claude for an `api/` or a `plugin/` when your idea needs one.

It then asks what you want to build for Up. Describe your idea: Claude plans it with you.

After an SDK upgrade (`npm update` or a new version in `miniapp/package.json`), reinstall the plugin:

```bash
claude plugin uninstall up-miniapps-sdk@up-miniapps
claude plugin install up-miniapps-sdk@up-miniapps
```

## Settings of the mini-app (`miniapp.yaml`)

`miniapp.yaml`, at the root of the repository, holds what the backoffice shows of the mini-app: its identity and how it looks.

- The platform writes it with the values of the backoffice whenever it is missing and those values are known: when it creates the repository, and again if the file is deleted. It never overwrites it.
- The platform reads its deployment sections at each deploy (`docs/deploy.md`).
- CI does not apply its display settings to the backoffice yet (2026-11-20). The value set in the Studio (the backoffice) is the one used. Keep both equal.
- `deviceTypes` is left out (a comment instead) while the backoffice holds no known device.
- Fields: `uuid` and `slug` (never change), `name`, `description`, `logo`, `darkTheme`, `deviceTypes`. `miniapp.schema.json` describes each one; editors that read the `yaml-language-server` comment check the file as you type. The shell computes the gradient of the app card from the logo. An older file may still hold `cardStyle`: the CI ignores it, delete the line.
- `logo` is the path of a `.webp` image of this repository, for example `assets/logo.webp`; `null` keeps the logo set in the backoffice.
- Never put a secret or an environment variable in it.

## Stop

`Ctrl+C` in the terminals. Stopping the workspace in Coder stops everything; `/home/coder` is kept.
