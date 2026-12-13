import { displayName, type Device, type WanHealthSample } from "../domain";

function linkKbps(device: Device): number | null {
  const kbps = Math.max(device.rx_link_kbps ?? 0, device.tx_link_kbps ?? 0);
  return kbps > 0 ? kbps : null;
}

export function ActivityViz({
  devices,
  wan,
}: {
  devices: Device[];
  wan: WanHealthSample | null;
}) {
  const online = devices.filter((d) => d.presence === "online").length;
  const idle = devices.filter((d) => d.presence === "idle").length;
  const unseen = devices.filter((d) => d.presence === "unseen").length;
  const bars = devices
    .map((device) => ({ device, kbps: linkKbps(device) }))
    .sort((a, b) => (b.kbps ?? -1) - (a.kbps ?? -1))
    .slice(0, 12);
  const fastestKbps = Math.max(1, ...bars.map(({ kbps }) => kbps ?? 0));

  return (
    <section className="panel activity-panel">
      <header className="panel-head">
        <h2>Wi-Fi link rates</h2>
        <p>
          Bar height is each client's negotiated link rate, the higher of down
          and up, relative to the fastest client. Clients without a reported
          link rate show an empty bar.
        </p>
      </header>

      <div className="activity-grid">
        <div className="stat-stack">
          <div className="stat">
            <span className="stat-label">Online</span>
            <span className="stat-value">{online}</span>
          </div>
          <div className="stat">
            <span className="stat-label">Idle</span>
            <span className="stat-value">{idle}</span>
          </div>
          <div className="stat">
            <span className="stat-label">Unseen</span>
            <span className="stat-value">{unseen}</span>
          </div>
        </div>

        <div className="pulse-bars">
          {bars.map(({ device, kbps }) => {
            const value = kbps === null ? "—" : `${Math.round(kbps / 1000)}M`;
            const label = displayName(device);
            return (
              <div
                key={device.id}
                className="pulse-col"
                title={`${label} · ${value}`}
              >
                <span className="pulse-value mono">{value}</span>
                <div className="pulse-track">
                  {kbps === null ? null : (
                    <div
                      className="pulse-bar"
                      style={{
                        height: `${Math.max(4, Math.round((kbps / fastestKbps) * 100))}%`,
                      }}
                    />
                  )}
                </div>
                <span className="pulse-label">{label}</span>
              </div>
            );
          })}
          {bars.length === 0 ? (
            <p className="muted">No devices yet.</p>
          ) : null}
        </div>

        <div className="wan-card">
          <h3>WAN health</h3>
          {wan ? (
            <dl className="wan-metrics">
              <div>
                <dt>Latency</dt>
                <dd>{wan.latency_ms.toFixed(0)} ms</dd>
              </div>
              <div>
                <dt>Jitter</dt>
                <dd>{wan.jitter_ms.toFixed(0)} ms</dd>
              </div>
              <div>
                <dt>Loss</dt>
                <dd>
                  {wan.loss_pct === null ? "—" : `${wan.loss_pct.toFixed(0)}%`}
                </dd>
              </div>
            </dl>
          ) : (
            <p className="muted">Probe pending…</p>
          )}
        </div>
      </div>
    </section>
  );
}
