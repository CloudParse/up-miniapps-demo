import { getErrorMessage } from "@app/lib/errors";
import type { MockUser } from "@cloudparse/up-miniapps-sdk";
import { useEffect, useState } from "react";
import {
  activeTestUser,
  mockUserId,
  mockUsersOf,
  scopedTokenFor,
} from "./devHub";

// A scoped token lives 5 minutes: fetch a new one a minute before.
const REFRESH_MS = 4 * 60 * 1000;

export interface DevMockUsers {
  users: MockUser[];
  // True once the active user has its token: the mini-app may mount.
  ready: boolean;
  error: string;
  retry: () => void;
}

// Development only: the test users of the SDK simulator. Only the connected user gets
// a token, kept fresh (the SDK takes it from `mockUsers`, so a new array carries the
// renewal without restarting the app). Another user is connected through "Connected
// as", which reloads the page: this hook then runs again for that user.
export function useDevMockUsers(): DevMockUsers {
  const [tokens, setTokens] = useState<ReadonlyMap<string, string>>(new Map());
  const [error, setError] = useState("");
  // bumped by retry: runs the sign-in again after a failure
  const [attempt, setAttempt] = useState(0);

  // biome-ignore lint/correctness/useExhaustiveDependencies: `attempt` only restarts the effect
  useEffect(() => {
    const user = activeTestUser();
    let cancelled = false;
    const refresh = async () => {
      try {
        const token = await scopedTokenFor(user);
        if (!cancelled) {
          setTokens(new Map([[mockUserId(user), token]]));
          setError("");
        }
      } catch (cause) {
        if (!cancelled) setError(getErrorMessage(cause));
      }
    };
    void refresh();
    const timer = window.setInterval(() => void refresh(), REFRESH_MS);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [attempt]);

  return {
    error,
    ready: tokens.size > 0,
    retry: () => {
      setError("");
      setAttempt((n) => n + 1);
    },
    users: mockUsersOf(tokens),
  };
}
