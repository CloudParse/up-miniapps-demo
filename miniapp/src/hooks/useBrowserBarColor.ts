import { BRAND_COLORS } from "@app/utils/constants/brand";
import { sdk } from "@cloudparse/up-miniapps-sdk";
import { useEffect } from "react";

/**
 * Gives the host the colour at the bottom of the app (the bottom navigation), once the app is initialized and on every
 * theme change. On the Up website, when the app fills a phone screen, the browser (Chrome on Android) paints its
 * navigation bar with it. The Up app ignores `navigationBarColor`: there the app already draws behind the bars.
 */
export function useBrowserBarColor(isDark: boolean, ready: boolean): void {
  useEffect(() => {
    if (!ready) return;
    const navigationBarColor = isDark
      ? BRAND_COLORS.navBgDark
      : BRAND_COLORS.navBgLight;
    // A colour is cosmetic: a host that refuses the request must not break the app.
    sdk.ui.setSystemBarsStyle({ navigationBarColor }).catch(() => undefined);
  }, [isDark, ready]);
}
