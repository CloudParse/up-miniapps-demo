// Mirror of the @theme tokens in styles/index.css, for values that cannot be
// className utilities (canvas QR rendering, the browser's navigation bar).
// Keep the two in sync.
export const BRAND_COLORS = {
  accentPrimary: "#7dd3fc",
  accentSecondary: "#a78bfa",
  ink: "#0b0d12",
  // --brand-nav-bg of the dark and light themes: the colour at the bottom of the app (BottomNav).
  navBgDark: "#0f131b",
  navBgLight: "#ffffff",
  surface: "#ffffff",
} as const;
