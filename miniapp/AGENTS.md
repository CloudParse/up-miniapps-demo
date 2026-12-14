# miniapp/AGENTS.md: mini-app (`up-miniapps-demo-miniapp`, minimal base)

Read the root `AGENTS.md` first (architecture, security rules, mandatory final review). This file covers the mini-app only.

Paths in this file are relative to the repository root. The absolute paths of this workspace are in `AGENTS.local.md` (`CLAUDE.local.md` points to it), written by `up-project-setup` (git-ignored).

## Stack

- React 19, TypeScript (strict), Vite, Tailwind CSS v4, Jotai, Biome. `maplibre-gl` and `@vis.gl/react-maplibre` stay installed for the day a map is asked for (the map screen of the demo repository `up-miniapps-demo` is the example); no screen uses them yet.
- The CloudParse SDK [`@cloudparse/up-miniapps-sdk`](https://www.npmjs.com/package/@cloudparse/up-miniapps-sdk) 0.22.0 (pinned in `miniapp/package.json`).
- Typography: the SDK stylesheet ships the Up font pair. Figtree is the UI font (`font-sans`, the default). Bricolage Grotesque is for display text only (`font-display`: screen titles, section titles, card headlines, dialog titles, avatar initials).
- Node.js 26 LTS (the SDK declares `engines.node >=26`).

```bash
npm install
cp .env.template .env      # VITE_BACKEND_URL is empty: no backend yet
npm run dev                # port 21515: open the workspace app "Mini-app" (../docs/coder.md), runs in the SDK phone simulator (connected as the first test user)
npm run check:write        # Biome: format + lint + organise imports
npm run typecheck
npm run build              # up-sdk build: ONE self-contained dist/index.html
npm run build:widgets      # up-sdk build-widgets, after `build`: dist/widget.base64.gz and dist/widgets.json
```

## How a mini-app talks to Up

A mini-app is a web page loaded in a WebView inside the Up shell. It never talks to the phone or to Up directly: everything goes through the **SDK bridge** (`sdk`), which sends messages to the shell and receives events back.

Outside the shell (your browser), `SDKProvider` mounts a **simulator**: a phone frame with mock answers, so you develop without a phone. Inside the shell it does nothing.

### Boot sequence (wired in `src/App.tsx`, keep it)

1. Wrap the whole tree in `<SDKProvider>`.
2. Call `sdk.initialize({ isDark })` once. The answer carries `insets` (safe areas) and `env` (including the backend URL the Hub registered for the app). Pass `isDark` here, never in a later `updateContext`.
3. Store the answer in `contextAtom`. Merge later `GlobalEvent.UPDATE_CONTEXT` pushes into it with `mergeShellContext`; never replace it (the push is partial).
4. Listen to `UIEvent.BACK_GESTURE` (`handleBack` in `App.tsx`): an open overlay closes first, then the exit modal.
5. A failed boot ends in a visible `ErrorScreen` with a retry and an exit path. Never a silent spinner.

### Calling a backend (none yet)

This template has no backend and no `services/backend.ts`. Do not add one unless the person asks for data that must live on a server. SDK storage covers local state.

When a backend is asked for:

- Add `api/` (skill `up-miniapp-api`, structure in the demo repository `up-miniapps-demo`), and the `api` section of `miniapp.yaml` (`docs/deploy.md`).
- Add `src/services/backend.ts` with `createApiService`. The URL comes from the platform first (`window.__UP_BACKEND_URLS__`, then `env.backendUrl`, then an `UPDATE_CONTEXT` event), then from `VITE_BACKEND_URL` in development. Never invent one: a missing backend shows a visible empty state.
- Set `VITE_BACKEND_URL=/api/v1` in `.env.template`. `vite.config.ts` already forwards `/api/` (WebSocket included) to `127.0.0.1:21514`, where `api/` listens.
- Requests go through the shell, which attaches the user's token. Never hand-roll `fetch`.

Always true, with or without a backend:

- `vite.config.ts` `hostGuard` (`../dev-tools/hostGuard.ts`): the dev server answers 403 to any Host header that is not allowed, IP addresses included (Vite 8 lets IP hosts through `server.allowedHosts`). In a Coder workspace it allows the port URL host of 21515, read from `VSCODE_PROXY_URI`, and the dashboard app host; loopback names and `DEV_ALLOWED_HOSTS` complete the list.
- Test users (development only): without `VITE_DEV_TOKEN`, `App.tsx` gives the 15 users of the DEV backend (`src/dev/devHub.ts`) to `SDKProvider` as `mockUsers`. There is no selection screen: the simulator connects as the first user and its panel "Connected as" switches user (the page reloads). Only the connected user has a real scoped token (5 minutes), renewed every 4 minutes by `useDevMockUsers`. The token of a user is fetched when that user is connected, not before: the SDK reads `mockUsers[].token` as given. `src/dev/` signs in through the Vite proxy `/hub/` and is cut out of a production build (`import.meta.env.DEV` guards).
- On the Up website the mini-app runs in a phone mock (computer) or fullscreen (phone), and some capabilities are not supported (fidelity, camera, location...). `src/lib/errors.ts` turns the web host answer into a clear message. Details: `docs/web-launcher.md`.

Look signatures up in the SDK README or its `.d.ts`; never guess a method name.

## Resources: read these while you build

The SDK capabilities (map, journeys, QR codes, realtime, storage, haptics, permissions, account, achievements, payment) are not used in this template. Look them up in the SDK Storybook and in the skill `up-miniapp-builder`; the demo repository `up-miniapps-demo` has a working screen for each.

- **Storybook** (live demos of every SDK component and capability): [SDK README, "Storybook" section](https://www.npmjs.com/package/@cloudparse/up-miniapps-sdk?activeTab=readme#storybook).
- **Claude Code plugin** (SDK reference, tested recipes, mandatory mini-app rules, `/new-miniapp` scaffold): it ships inside the npm package. Install it from `node_modules/@cloudparse/up-miniapps-sdk/claude-plugin` (step 4 of the root `SETUP.md`); reinstall it after every SDK upgrade.
- All package versions: [npm versions page](https://www.npmjs.com/package/@cloudparse/up-miniapps-sdk?activeTab=versions).

## Structure

```text
src/
├── main.tsx            entry: SDK stylesheet (ships the Up fonts), Tailwind
├── App.tsx             SDKProvider, boot gate, back gesture, exit modal, one home screen
├── config/             env.ts (reads import.meta.env, see Rules)
├── atoms/              one Jotai atom file per domain (context, boot, navigation, eventLog)
├── lib/                cn() with registered tokens, errors, loadState, layout (top-bar floor), store
├── services/           shellContext merge
├── hooks/              useAction (button state), useSdkEvent (ref-stable subscription), useBrowserBarColor (colour of the browser's navigation bar on the Up website, `docs/web-launcher.md`)
├── components/
│   ├── ui/             Button, Card, Badge, Input, Switch, Skeleton, Dialog, SegmentedControl
│   ├── layout/         AppShell, TopBar, ExitButton, SplashScreen, ErrorScreen, EmptyState, ScreenTitle
│   └── modals/         ConfirmModal (generic); ExitConfirmModal comes from the SDK
├── features/           one folder per screen: home
├── widgets/            the widget bundle (widgets.json, widget.html): ../docs/widgets.md
├── dev/                development-only test users and their tokens (cut out of the production build)
└── styles/index.css    @theme tokens, dark/light via [data-theme]
```

### Adding a feature

1. Put the screen under `features/<area>/` and reuse the layout and ui primitives.
2. Requests go through `services/`: one service per backend resource, wire type and mapping to the UI type in that file only.
3. State that must survive tab switches goes in an atom in `atoms/`, as a `LoadState` (`idle | loading | ready | error`), loaded once by a loader function.
4. Expose it from the home screen or a new screen reached through `atoms/navigation.ts`. A bottom navigation is not there: add one only when there are several top-level screens.
5. Run `npm run check:write`, `npm run typecheck`, `npm run build`, then walk the golden path in the simulator.

## Rules

- **Insets**: each bar applies the inset of its own edge (`TopBar` with `topBarPaddingTop`, a bottom bar with `insetBottom`), never the root. `AppShell` applies only left and right insets.
- **Dialogs**: `components/ui/dialog.tsx` portals into `usePhoneContainer()` from the SDK and centres with `left-1/2 top-1/2` plus a translate. Never a viewport unit, never `document.body`.
- **Exit**: the top-left `ExitButton` opens the SDK's `ExitConfirmModal`; only its confirm calls `sdk.ui.exit()`. Sub-pages use a ChevronLeft back button.
- **Layout**: `h-full`, never `h-screen` or `100dvh` (the simulator mounts the app in a scaled box). Scrollbars are hidden app-wide.
- **Touch-only WebView**: no `hover:`, `focus:` or `active:` variants.
- **Tokens only**: colours and sizes come from the `@theme` tokens in `styles/index.css`. No hex values or bracket sizes in components. Mirror non-className values in `utils/constants/brand.ts`. A new token is registered in `lib/utils.ts` (`extendTailwindMerge`), or `cn()` silently drops the class.
- **SDK classes**: `styles/index.css` keeps `@source "../../node_modules/@cloudparse/up-miniapps-sdk/dist"`, so Tailwind generates the classes the SDK components use.
- **State**: Jotai, implicit default store (`lib/store.ts` reaches it outside React), one atoms file per domain, derived state as read-only `atom((get) => ...)`. Loads are cached in atoms once; only a pull-to-refresh forces a reload.
- **Props**: a named, exported `interface FooProps`. No `React.FC`. `unknown`, never `any`.
- **No `window.alert` / `confirm`**: use `Dialog` / `ConfirmModal`. Never render backend or user text as HTML.
- **QR codes** go through `sdk.qrCode.generate`, never a local QR library.
- **Environment variables**: declared in `src/vite-env.d.ts` and `.env.template`, read only in `config/env.ts`. Two exceptions read `import.meta.env.DEV`: `src/dev/devHub.ts` and `App.tsx`. Both guard the development tooling. Dev-only values are blanked when `import.meta.env.PROD`.
- **Imports** use the `@app/*` alias. Biome sorts imports and keys: run `npm run check:write` before committing.
- **Dependencies**: add one only when the SDK, React or the platform cannot do the job.
- **Language**: UI text is French. Code, identifiers and comments are English.

## Definition of done

`npm run check`, `npm run typecheck`, `npm run build` and `npm run build:widgets` (only with a `widgets` section) pass, then the **mandatory final review** of the root `AGENTS.md` (section 7) is done, with the frontend points in mind: no secret in the bundle, no monolithic component, reusable pieces extracted, no dead code.
