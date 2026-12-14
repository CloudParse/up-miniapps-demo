import { ScreenTitle } from "@app/components/layout/ScreenTitle";
import { APP_CONFIG } from "@app/config/env";
import { UpWidgets } from "@cloudparse/up-miniapps-sdk";

/** The only screen of the minimal mini-app. Replace it with the real first screen. */
export function HomeScreen() {
  return (
    // Asks the Up app to download every widget of widgets.json. On the first screen, so they arrive as soon as the mini-app
    // opens. It renders its children at once.
    <UpWidgets>
      <div className="flex min-h-0 flex-1 flex-col gap-4 p-4">
        <ScreenTitle title={APP_CONFIG.appName} />
      </div>
    </UpWidgets>
  );
}
