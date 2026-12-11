# Widgets

A widget is a small view of your mini-app. Members put it on the Up home screen or share it into a conversation. Games have no widgets.

This template ships one example widget, `welcome`.

| File | Role |
| --- | --- |
| `miniapp/widgets.json` | The list of widgets. |
| `miniapp/widget.html` | The one page of all widgets. |
| `miniapp/src/widgets/` | The widget code and its CSS. |
| `miniapp/src/features/home/HomeScreen.tsx` | `<UpWidgets>`: asks the Up app to download every widget when the mini-app opens. |
| `miniapp.yaml`, section `widgets` | Publishes them (`docs/deploy.md`). |

## `widgets.json`

- `entry`: the HTML file, next to `widgets.json`.
- `widgets`: 1 to 5 entries. No other key is accepted.
  - `id`: `^[a-z][a-z0-9-]{0,31}$`, unique. Keep it stable: shares and home screens refer to it.
  - `name.fr`, `name.en`: 1 to 40 characters.
  - `description.fr`, `description.en`: 0 to 120 characters.
  - `sizes`: `small` (160 pt high), `medium` (240 pt high), or both.
  - `surfaces`: `home`, `chat`, or both.

## Write a widget

Call `defineWidget(id, (context, root) => cleanup?)` once per id.

`context` holds:
- `widgetId`, `size`, `surface`.
- `theme` (`light` or `dark`), `language` (`fr` or `en`), `online`.
- `params`: the parameters of a share or of a home widget. Anyone can forge them.
- `viewer`: `{ uuid, firstName }`, or `null` until the member accepts the notice of the Up app. Render something useful for `null`.

Rules:
- Import only `@cloudparse/up-miniapps-sdk/widget`, `widget.css` and files of `src/widgets/`. The mini-app, its atoms and the SDK bridge do not exist in a widget.
- A widget takes no touch. A tap on the card opens the mini-app.
- No storage, camera, microphone or location.
- Data comes from `context` and `widget.fetch(path)`. Never call `fetch`, `XMLHttpRequest` or a WebSocket.
- Write text with `textContent`. Never `innerHTML`.
- A widget bundle is public. Never put a secret in it.

## Data from your backend

`widget.fetch("/sessions/next")` is a `GET` on your backend, made by the Up app. It needs an `api/`.

- The path starts with `/` and is added to the backend URL of the mini-app (`/api/v1` included).
- At most 3 calls per render, 100 KB per response, 5 seconds per call.
- Responses: JSON, plain text, PNG, JPEG or WebP.
- It never rejects. Check `ok` and `error`. `fromCache` is `true` when the answer is served offline.
- The call is authenticated only after the member accepted the notice. The route must handle both cases.
- `viewer` is for display. The backend trusts only the token, never an id sent in the path.

## Open and share the mini-app

- A mini-app opened from a card gets `params.share` (`{ params, widgetId? }`) in the answer of `sdk.initialize()`. It is untrusted input.
- To share from the mini-app: `sdk.chat.isAvailable()`, then `sdk.chat.shareApp()` or `sdk.chat.shareWidget()`. Put identifiers only in `params`, never a token or another person's data.

SDK signatures: the README of `@cloudparse/up-miniapps-sdk`, sections "Chat shares and widgets" and "Widgets".

## Build and preview

```bash
cd miniapp
npm run build
npm run build:widgets    # dist/widget.base64.gz and dist/widgets.json
```

- Run `build:widgets` after `build`: `npm run build` empties `dist/`.
- The build fails above 300 KB gzipped, 1 MB of HTML or 16 KB of manifest. The Up fonts of `widget.css` already take about 80 KB of the 300 KB.

To preview, render `WidgetPreview` in a screen of the mini-app, in development only. Remove it before you commit.

```tsx
import { WidgetPreview } from "@cloudparse/up-miniapps-sdk/devtools";
import "@cloudparse/up-miniapps-sdk/devtools.css";

<WidgetPreview src="/widget.html" widgetId="welcome" />;
```

It shows the four cases (chat and home, small and medium). Pass `viewer`, `params`, `theme`, `language` or `onFetch` to test them. The preview is not the sandbox of the Up app: storage works in it and not on a phone.

## Remove the widgets

Delete `miniapp/widgets.json`, `miniapp/widget.html`, `miniapp/src/widgets/`, the `build:widgets` script, `<UpWidgets>` and the `widgets` section of `miniapp.yaml`. Keep `.gitea/workflows/deploy-widgets.yml`.
