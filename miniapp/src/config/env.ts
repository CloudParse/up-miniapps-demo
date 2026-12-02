import { resolveDevBackendUrl } from "@app/lib/devWsUrl";
import { simulatorFrameFrom } from "@app/lib/simulatorFrame";

export const APP_CONFIG = {
  appName: "Up Demo",
  backendUrl: import.meta.env.PROD
    ? ""
    : resolveDevBackendUrl(import.meta.env.VITE_BACKEND_URL),
  devToken: import.meta.env.PROD
    ? ""
    : (import.meta.env.VITE_DEV_TOKEN?.trim() ?? ""),
  isDev: import.meta.env.DEV,
  // Development only: `?frame=0` removes the simulator phone mock to check a large screen.
  simulatorFrame: import.meta.env.PROD
    ? true
    : simulatorFrameFrom(window.location.search),
} as const;
