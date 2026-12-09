import { bootAtom } from "@app/atoms/boot";
import { contextAtom, isDarkAtom } from "@app/atoms/context";
import { overlayAtom } from "@app/atoms/navigation";
import { AppShell } from "@app/components/layout/AppShell";
import { ErrorScreen } from "@app/components/layout/ErrorScreen";
import { ExitButton } from "@app/components/layout/ExitButton";
import { SplashScreen } from "@app/components/layout/SplashScreen";
import { TopBar } from "@app/components/layout/TopBar";
import { APP_CONFIG } from "@app/config/env";
import { useDevMockUsers } from "@app/dev/useDevMockUsers";
import { HomeScreen } from "@app/features/home/HomeScreen";
import { useBrowserBarColor } from "@app/hooks/useBrowserBarColor";
import { useSdkEvent } from "@app/hooks/useSdkEvent";
import { getErrorMessage } from "@app/lib/errors";
import { appStore } from "@app/lib/store";
import { mergeShellContext } from "@app/services/shellContext";
import {
  ExitConfirmModal,
  GlobalEvent,
  type IContextState,
  SDKProvider,
  sdk,
  UIEvent,
} from "@cloudparse/up-miniapps-sdk";
import { useAtom, useAtomValue } from "jotai";
import { useCallback, useEffect } from "react";

// This app's own theme choice, passed to sdk.initialize({isDark}) and recorded into contextAtom right after.
const INITIAL_IS_DARK = true;

// The back gesture and the top-left button: an open overlay closes first, the exit confirmation is the last resort.
function handleBack() {
  const overlay = appStore.get(overlayAtom);
  appStore.set(
    overlayAtom,
    overlay.kind === "none" ? { kind: "exit" } : { kind: "none" },
  );
}

// Development without VITE_DEV_TOKEN: the simulator signs in as a test user of the DEV backend. `import.meta.env.DEV` is a
// literal, so the production build keeps ShellApp only and drops src/dev/ entirely.
const USE_DEV_USERS = import.meta.env.DEV && APP_CONFIG.devToken === "";

function ShellApp() {
  return (
    <SDKProvider
      debug={false}
      // Edge to edge needs the phone mock: without it, the app would mount outside the page.
      edgeToEdge={APP_CONFIG.simulatorFrame}
      frame={APP_CONFIG.simulatorFrame}
      mockJWTToken={APP_CONFIG.devToken}
    >
      <MiniApp />
    </SDKProvider>
  );
}

// The simulator connects as the first test user with no question. "Connected as" in its panel switches user.
function TestUserApp() {
  const devUsers = useDevMockUsers();
  return (
    <SDKProvider
      debug={false}
      edgeToEdge={APP_CONFIG.simulatorFrame}
      frame={APP_CONFIG.simulatorFrame}
      mockUsers={devUsers.users}
    >
      {devUsers.ready ? (
        <MiniApp />
      ) : devUsers.error !== "" ? (
        <ErrorScreen
          insetTop={0}
          message={devUsers.error}
          onExit={() => void sdk.ui.exit()}
          onRetry={devUsers.retry}
        />
      ) : (
        <SplashScreen />
      )}
    </SDKProvider>
  );
}

export default USE_DEV_USERS ? TestUserApp : ShellApp;

function MiniApp() {
  const [context, setContext] = useAtom(contextAtom);
  const [bootState, setBootState] = useAtom(bootAtom);
  const isDark = useAtomValue(isDarkAtom);
  const [overlay, setOverlay] = useAtom(overlayAtom);

  const bootApp = useCallback(async () => {
    setBootState({ phase: "loading" });
    try {
      const response = await sdk.initialize({ isDark: INITIAL_IS_DARK });
      setContext((previous: IContextState) =>
        mergeShellContext(previous, {
          env: response.env,
          insets: response.insets,
          isDark: INITIAL_IS_DARK,
        }),
      );
      setBootState({ phase: "ready" });
    } catch (error) {
      setBootState({ message: getErrorMessage(error), phase: "error" });
    }
  }, [setBootState, setContext]);

  useEffect(() => {
    void bootApp();
  }, [bootApp]);

  useEffect(() => {
    document.documentElement.dataset.theme = isDark ? "dark" : "light";
  }, [isDark]);

  useBrowserBarColor(isDark, bootState.phase === "ready");

  useSdkEvent<unknown>(GlobalEvent.UPDATE_CONTEXT, (data) => {
    setContext((previous: IContextState) => mergeShellContext(previous, data));
  });

  useSdkEvent<unknown>(UIEvent.BACK_GESTURE, handleBack);

  if (bootState.phase === "loading") {
    return <SplashScreen />;
  }

  if (bootState.phase === "error") {
    return (
      <ErrorScreen
        insetTop={context.insets.top}
        message={bootState.message}
        onExit={() => setOverlay({ kind: "exit" })}
        onRetry={() => void bootApp()}
      />
    );
  }

  return (
    <AppShell insets={context.insets}>
      <TopBar
        insetTop={context.insets.top}
        leading={
          <ExitButton
            mode="exit"
            onPress={() => setOverlay({ kind: "exit" })}
          />
        }
        title={APP_CONFIG.appName}
      />
      <main className="flex min-h-0 flex-1 flex-col">
        <HomeScreen />
      </main>
      <ExitConfirmModal
        appName={APP_CONFIG.appName}
        isOpen={overlay.kind === "exit"}
        onClose={() => setOverlay({ kind: "none" })}
        onConfirm={() => {
          setOverlay({ kind: "none" });
          void sdk.ui.exit();
        }}
      />
    </AppShell>
  );
}
