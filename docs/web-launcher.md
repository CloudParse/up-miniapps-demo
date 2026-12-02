# The web launcher: your mini-app on the Up website

People open a mini-app in the Up app on a phone, and also on the Up website (the "web launcher"). This page explains what the website does with your mini-app and what you must know when you build it. Last audited: 2026-11-23.

## Which mini-apps show on the website

- Only mini-apps with the web platform enabled and a published bundle. Publish a bundle with the button **Déployer le frontend** in the Studio (`docs/deploy.md`).
- The website shows the app to the members of the organisation. Test it as a member (a person without Studio rights), not only as an admin.

## How it looks

| Where the person is | What they see |
| --- | --- |
| A computer | Your mini-app inside a phone mock. A control **Écran** above the app picks the phone: Pixel 10 or iPhone 16. The choice is kept in the browser and restarts the app. |
| A phone, a tablet (any touch screen), or a window narrower than 600 px | No mock. The mini-app fills the whole page, like in the Up app. The exit button of the mini-app (`sdk.ui.exit()`) goes back to the list of mini-apps. |
| The fullscreen display (a phone, a tablet, or a window narrower than 600 px), in a browser that has the Fullscreen API (Chrome, Brave, Edge, Firefox on Android or on a computer) | A small **Plein écran** button hides the address bar and the browser buttons. It needs a tap. It also shows in a narrow desktop window. |
| Safari on iPhone | Safari has no fullscreen API for a page. Use **Add to Home Screen** in the share menu: the site then opens without any browser bar. |
| A phone, site added to the home screen | Already without browser bars. The **Plein écran** button is not shown. |

You write nothing for this. `<SDKProvider>` of `@cloudparse/up-miniapps-sdk` 0.17.0 reads `window.__UP_RENDER_AS__`, which the launcher sets, and draws the phone mock by itself. Rules:

- Keep this default display. Never set `renderAs` on `<SDKProvider>` unless the mini-app owner asks for it.
- Pin the SDK to 0.17.0 or newer (`miniapp/package.json` pins 0.19.0). An older SDK draws no mock.
- Build with `npm ci` before you upload the bundle. The bundle contains the SDK version of your lock file.
- Use `h-full` or `100%` for the height of your layout. Never `100vh`, `100dvh` or `h-screen`. In the phone mock the screen is a box smaller than the browser window. `miniapp/src/components/layout/AppShell.tsx` shows how.
- The `edgeToEdge` and `frame` props of `<SDKProvider>` only change the simulator you get in a plain browser (`npm run dev`).
- In development, `?frame=0` in the mini-app address removes the simulator phone mock (`miniapp/src/lib/simulatorFrame.ts`). The simulated system bars stay at the window edges. Use it with a window at least 1280 px wide to check a large screen.

## The colour of the browser's navigation bar

On a phone, the browser draws its own navigation bar under the page (Chrome on Android). By default it takes the colours of the Up website. Your mini-app can give its own colour:

```ts
await sdk.ui.setSystemBarsStyle({ navigationBarColor: "#0f131b" });
```

- Needs `@cloudparse/up-miniapps-sdk` 0.19.0 or newer.
- Give the background colour at the bottom of your app, as a hex colour: `#rgb` or `#rrggbb`. Any other value is ignored.
- Send it after `sdk.initialize()`, and again when your theme changes. `null` gives back the colours of the website.
- It applies only when the mini-app fills the screen (a phone, a tablet, a narrow window). The phone mock on a computer ignores it.
- Chrome also uses this colour for its address bar while that bar shows.
- The Up app ignores `navigationBarColor`: there your app already draws behind the system bars. The icon styles (`statusBar`, `navigationBar`) keep working in the Up app.
- Safari on iPhone has no such bar to colour.
- The demo does it in `miniapp/src/hooks/useBrowserBarColor.ts`, with the colours of `BRAND_COLORS` (`miniapp/src/utils/constants/brand.ts`). Those mirror `--brand-nav-bg` of `miniapp/src/styles/index.css`: keep the two in sync.

## How your code runs in the frame

The website runs your bundle in a sandboxed frame (`sandbox="allow-scripts allow-forms"`, no `allow-same-origin`). Consequences:

- Your code cannot read the website's cookies, storage or DOM. This is by design.
- `localStorage` and `sessionStorage` exist but live in memory for the life of the tab. Use `sdk.storage` for anything you want to read again.
- A Web Worker made from a `Blob` works (the map libraries do this). The `fetch` of a `blob:` URL of your own Blob works too.
- Your network calls go through the host bridge (`sdk.network`, `createApiService`). They carry the person's token for your mini-app, only toward your backend and the origins in `allowedOrigins`.

## What the web host supports

The website answers the bridge requests below. Everything else answers `<REQUEST> is not supported by the UP web host`.

| Works | Does nothing (accepted, no effect) | Not supported on the website |
| --- | --- | --- |
| `sdk.initialize`, context, user profile, network requests, storage and secure storage (in memory), permissions request (asks the person for this mini-app, then the browser), location and location stream, image pick and save, camera (QR scan), fidelity points (balance, history, spend), achievements (list and by slug), user data in the database, exit | debug log, scroll configuration, system bars hidden, system bar icon styles (`navigationBarColor` works, see above), haptics | payment (coming soon, no host handles it yet), routing and navigation, activity |

The first location read or camera use asks the person on the website. A refusal answers an error: show a clear message.

Design your screens so that an unsupported capability shows a clear message, not a crash. `miniapp/src/lib/errors.ts` turns the web host answer into a French message for the person, and every card of the demo uses it.

## Where the backend addresses come from

A mini-app never carries the address of its backend. The platform gives it, in this order of precedence (the SDK does the work in `createApiService` and `createWsService`):

1. `window.__UP_BACKEND_URLS__` (`{ http, ws }`): set by the launcher before your code runs, from the addresses registered for the mini-app.
2. `sdk.getEnv()` (`backendUrl`, `wsBackendUrl`): filled by `sdk.initialize()`.
3. An `UPDATE_CONTEXT` event with a new `env`: sent when the backend is deployed after the person opened the app. The launcher asks the platform again every 8 seconds for 10 minutes while the address is missing.
4. Your own default (`VITE_BACKEND_URL` in development only).

Registered addresses follow one convention: `https://api.<mini-app>.app.<domain>/api/v1` for HTTP and `wss://api.<mini-app>.app.<domain>/api/v1/ws` for the WebSocket. Never put them in the code.

## Test it

1. Publish the bundle (button **Déployer le frontend**) and deploy the backend (button **Déployer le backend**).
2. Open the website as a member: `https://<organisation domain>/org/<organisation>/apps`.
3. On a computer, check that the phone mock shows. Try both phones of the **Écran** control: Pixel 10 and iPhone 16.
4. On a phone and on a tablet, check the fullscreen display with no mock. Check the exit button.
5. Open the browser console: a CORS error on an image means the file is not served by your bucket host. Bucket hosts answer with `Access-Control-Allow-Origin: *` for reads.
