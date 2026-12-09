import { ScreenTitle } from "@app/components/layout/ScreenTitle";
import { APP_CONFIG } from "@app/config/env";

/** The only screen of the minimal mini-app. Replace it with the real first screen. */
export function HomeScreen() {
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4 p-4">
      <ScreenTitle title={APP_CONFIG.appName} />
    </div>
  );
}
