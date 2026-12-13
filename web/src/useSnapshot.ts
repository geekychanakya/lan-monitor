import { useCallback, useEffect, useState } from "react";

import { fetchSnapshot } from "./api";
import { type Snapshot, parseSnapshot } from "./domain";

type SnapshotState =
  | { kind: "loading" }
  | { kind: "ready"; snapshot: Snapshot; live: boolean }
  | { kind: "error"; message: string };

function newer(prev: SnapshotState, snapshot: Snapshot, live: boolean): SnapshotState {
  if (prev.kind === "ready" && prev.snapshot.at > snapshot.at) {
    return prev.live === live ? prev : { ...prev, live };
  }
  return { kind: "ready", snapshot, live };
}

export function useSnapshot(): {
  state: SnapshotState;
  apply: (snapshot: Snapshot) => void;
} {
  const [state, setState] = useState<SnapshotState>({ kind: "loading" });

  const apply = useCallback((snapshot: Snapshot) => {
    setState((prev) => newer(prev, snapshot, prev.kind === "ready" && prev.live));
  }, []);

  useEffect(() => {
    let cancelled = false;

    fetchSnapshot().then(
      (snapshot) => {
        if (!cancelled) {
          apply(snapshot);
        }
      },
      (error: unknown) => {
        if (!cancelled) {
          const message =
            error instanceof Error ? error.message : "failed to load snapshot";
          setState((prev) => (prev.kind === "ready" ? prev : { kind: "error", message }));
        }
      },
    );

    const source = new EventSource("/api/events");
    source.onmessage = (event) => {
      let raw: unknown;
      try {
        raw = JSON.parse(event.data);
      } catch {
        return;
      }
      const snapshot = parseSnapshot(raw);
      if (snapshot) {
        setState((prev) => newer(prev, snapshot, true));
      }
    };
    source.onerror = () => {
      setState((prev) => (prev.kind === "ready" ? { ...prev, live: false } : prev));
    };

    return () => {
      cancelled = true;
      source.close();
    };
  }, [apply]);

  return { state, apply };
}
