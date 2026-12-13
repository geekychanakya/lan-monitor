import type {
  BlockState,
  ConnectionKind,
  DeviceType,
  DiscoverySource,
  Presence,
} from "../domain";

const DEVICE_TYPE_LABELS: Record<DeviceType, string> = {
  phone: "Phone",
  tablet: "Tablet",
  tv: "TV",
  laptop: "Laptop",
  router: "Router",
  iot: "IoT",
  unknown: "Type ?",
};

function presenceLabel(presence: Presence): string {
  switch (presence) {
    case "online":
      return "Online";
    case "idle":
      return "Idle";
    case "unseen":
      return "Unseen";
    default: {
      const _exhaustive: never = presence;
      return _exhaustive;
    }
  }
}

function connectionLabel(kind: ConnectionKind): string {
  switch (kind) {
    case "wifi24":
      return "2.4 GHz";
    case "wifi5":
      return "5 GHz";
    case "ethernet":
      return "Ethernet";
    case "unknown":
      return "Link ?";
    default: {
      const _exhaustive: never = kind;
      return _exhaustive;
    }
  }
}

function blockLabel(state: BlockState): string {
  switch (state) {
    case "allowed":
      return "Allowed";
    case "blocked":
      return "Blocked";
    case "unknown":
      return "Filter ?";
    default: {
      const _exhaustive: never = state;
      return _exhaustive;
    }
  }
}

export function PresenceBadge({ presence }: { presence: Presence }) {
  return (
    <span className={`badge presence presence-${presence}`}>
      <span className="dot" aria-hidden />
      {presenceLabel(presence)}
    </span>
  );
}

export function ConnectionBadge({ kind }: { kind: ConnectionKind }) {
  return <span className="badge connection">{connectionLabel(kind)}</span>;
}

export function DeviceTypeBadge({ type }: { type: DeviceType }) {
  return <span className="badge connection">{DEVICE_TYPE_LABELS[type]}</span>;
}

export function BlockBadge({ state }: { state: BlockState }) {
  return <span className={`badge block block-${state}`}>{blockLabel(state)}</span>;
}

export function SourceBadges({ sources }: { sources: DiscoverySource[] }) {
  return (
    <div className="source-row">
      {sources.map((source) => (
        <span key={source} className="badge source">
          {source}
        </span>
      ))}
    </div>
  );
}
