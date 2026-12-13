import type { BandwidthSample } from "../domain";

function formatBps(value: number | null): string {
  if (value === null) {
    return "n/a";
  }
  if (value < 1000) {
    return `${value.toFixed(0)} B/s`;
  }
  if (value < 1_000_000) {
    return `${(value / 1000).toFixed(1)} KB/s`;
  }
  return `${(value / 1_000_000).toFixed(2)} MB/s`;
}

export function ActivityChart({ sample }: { sample: BandwidthSample | undefined }) {
  const quality = sample?.quality ?? "unavailable";

  if (quality === "unavailable" || sample === undefined) {
    return (
      <div className="activity activity-empty">
        <span className="activity-label">Activity</span>
        <span className="activity-value">unavailable from this Mac</span>
      </div>
    );
  }

  const total = (sample.rx_bps ?? 0) + (sample.tx_bps ?? 0);
  const height = Math.max(8, Math.min(100, Math.round(Math.log10(total + 10) * 28)));

  return (
    <div className="activity">
      <div className="activity-head">
        <span className="activity-label">
          Activity · {quality === "estimated" ? "estimated mock" : "measured"}
        </span>
        <span className="activity-value">
          ↓ {formatBps(sample.rx_bps)} · ↑ {formatBps(sample.tx_bps)}
        </span>
      </div>
      <div className="activity-bar-track" aria-hidden>
        <div
          className={`activity-bar-fill quality-${quality}`}
          style={{ width: `${height}%` }}
        />
      </div>
    </div>
  );
}
