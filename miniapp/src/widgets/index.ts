// The widget bundle (`npm run build:widgets`, ids in widgets.json). It runs outside the mini-app, in a sandbox: data comes from its context and widget.fetch() only.
// import only the SDK widget entry and files of this folder. Guide: docs/widgets.md.
import "@cloudparse/up-miniapps-sdk/widget.css";
import "./widgets.css";
import { defineWidget } from "@cloudparse/up-miniapps-sdk/widget";

defineWidget("welcome", (context, root) => {
  const french = context.language === "fr";
  const hello = french ? "Bonjour" : "Hello";
  // The viewer is null until the member accepts the notice of the host.
  const name = context.viewer?.firstName;

  const card = document.createElement("div");
  card.className = "welcome";
  // textContent only, never HTML: names and share parameters are untrusted input.
  const title = document.createElement("h1");
  title.textContent = name ? `${hello} ${name}` : hello;
  card.append(title);

  if (context.size === "medium") {
    const hint = document.createElement("p");
    hint.textContent = french
      ? "Touchez pour ouvrir la mini-app."
      : "Tap to open the mini-app.";
    card.append(hint);
  }

  root.append(card);
});
