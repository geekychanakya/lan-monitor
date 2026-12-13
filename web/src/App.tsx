import { useMemo, useState } from "react";

import { ActivityViz } from "./components/ActivityViz";
import { DeviceCard } from "./components/DeviceCard";
import { RouterLogin } from "./components/RouterLogin";
import type { Presence, Snapshot } from "./domain";
import { useSnapshot } from "./useSnapshot";

type Filter = "all" | Presence;

function filterDevices(snapshot: Snapshot, filter: Filter) {
  return snapshot.devices.filter((device) => filter === "all" || device.presence === filter);
}

export function App() {
  const { state, apply } = useSnapshot();
  const [filter, setFilter] = useState<Filter>("all");
  const snapshot = state.kind === "ready" ? state.snapshot : null;

  const devices = useMemo(() => {
    if (!snapshot) {
      return [];
    }
    return filterDevices(snapshot, filter).sort((a, b) =>
      a.ip.localeCompare(b.ip, undefined, { numeric: true }),
    );
  }, [snapshot, filter]);

  const bandwidthById = useMemo(() => {
    const map = new Map<string, Snapshot["bandwidth"][number]>();
    if (!snapshot) {
      return map;
    }
    for (const sample of snapshot.bandwidth) {
      map.set(sample.device_id, sample);
    }
    return map;
  }, [snapshot]);

  if (state.kind === "loading") {
    return (
      <div className="shell loading-shell">
        <p>Loading LAN snapshot…</p>
      </div>
    );
  }

  if (state.kind === "error") {
    return (
      <div className="shell loading-shell">
        <p>Backend unreachable: {state.message}</p>
        <p className="muted">Start uvicorn on port 8765, then reload.</p>
      </div>
    );
  }

  if (!snapshot) {
    return null;
  }

  const live = state.live;

  return (
    <div className="shell">
      <div className="atmosphere" aria-hidden />
      <header className="topbar">
        <div>
          <p className="brand">LAN Monitor</p>
          <h1>Airtel Xstream Fiber</h1>
          <p className="lede">
            Local discovery and router-enforced controls. Bandwidth figures stay
            honest about what a Mac can measure.
          </p>
        </div>
        <div className="status-stack">
          <span className={`live-pill ${live ? "on" : "off"}`}>
            {live ? "SSE live" : "Polling"}
          </span>
          <span className="driver-pill">
            Driver · {snapshot.driver}
            {snapshot.health.ok ? "" : " · degraded"}
          </span>
        </div>
      </header>

      <RouterLogin router={snapshot.router} onSnapshot={apply} />

      <ActivityViz devices={snapshot.devices} wan={snapshot.wan} />

      <section className="panel devices-panel">
        <header className="panel-head row">
          <div>
            <h2>Devices</h2>
            <p>
              {snapshot.devices.length} discovered · block{" "}
              {snapshot.capabilities.block ? "enabled" : "unavailable"}
            </p>
          </div>
          <div className="filters">
            {(
              [
                ["all", "All"],
                ["online", "Online"],
                ["idle", "Idle"],
                ["unseen", "Unseen"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                className={filter === value ? "chip active" : "chip"}
                onClick={() => setFilter(value)}
              >
                {label}
              </button>
            ))}
          </div>
        </header>

        {!snapshot.capabilities.block ? (
          <p className="banner">
            {snapshot.capabilities.notes ||
              "Current driver cannot enforce per-device block. Discovery still works."}
          </p>
        ) : null}

        <div className="device-grid">
          {devices.map((device) => (
            <DeviceCard
              key={device.id}
              device={device}
              bandwidth={bandwidthById.get(device.id)}
              capabilities={snapshot.capabilities}
              onSnapshot={apply}
            />
          ))}
        </div>
      </section>

      <footer className="foot">
        <span>Localhost companion · no ARP spoofing</span>
        <span className="mono">updated {new Date(snapshot.at * 1000).toLocaleTimeString()}</span>
      </footer>
    </div>
  );
}
