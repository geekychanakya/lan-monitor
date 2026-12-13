export type DeviceId = string & { readonly __brand: "DeviceId" };

export type ConnectionKind = "wifi24" | "wifi5" | "ethernet" | "unknown";
export type Presence = "online" | "idle" | "unseen";
export type DeviceType =
  | "phone"
  | "tablet"
  | "tv"
  | "laptop"
  | "router"
  | "iot"
  | "unknown";
export type BlockState = "allowed" | "blocked" | "unknown";
export type DiscoverySource =
  | "arp"
  | "sweep"
  | "mdns"
  | "ssdp"
  | "router_dhcp"
  | "mock";
export type BandwidthQuality = "measured" | "estimated" | "unavailable";
export type BlockAction = "block" | "unblock";

export type Device = {
  id: DeviceId;
  ip: string;
  mac: string | null;
  hostname: string | null;
  device_type: DeviceType;
  friendly_name: string;
  custom_name: string | null;
  vendor: string | null;
  connection_kind: ConnectionKind;
  presence: Presence;
  block_state: BlockState;
  block_protected: boolean;
  last_seen_at: number;
  sources: DiscoverySource[];
  signal_dbm: number | null;
  link_mode: string | null;
  rx_link_kbps: number | null;
  tx_link_kbps: number | null;
};

export type BandwidthSample = {
  device_id: DeviceId;
  rx_bps: number | null;
  tx_bps: number | null;
  quality: BandwidthQuality;
  at: number;
};

export type WanHealthSample = {
  latency_ms: number;
  jitter_ms: number;
  loss_pct: number | null;
  download_mbps: number | null;
  at: number;
};

export type DriverCapabilities = {
  list_clients: boolean;
  block: boolean;
  unblock: boolean;
  per_device_bandwidth: boolean;
  wifi_radio_toggle: boolean;
  requires_credentials: boolean;
  notes: string;
};

export type DriverHealth = {
  ok: boolean;
  driver: string;
  detail: string;
};

export type RouterView = {
  host: string;
  username: string;
  has_password: boolean;
  authenticated: boolean;
  detail: string;
  admin_url: string;
};

export type Snapshot = {
  devices: Device[];
  bandwidth: BandwidthSample[];
  wan: WanHealthSample | null;
  capabilities: DriverCapabilities;
  health: DriverHealth;
  driver: string;
  at: number;
  router: RouterView;
};

export type BlockResult =
  | { status: "ok"; device_id: DeviceId; action: BlockAction; detail: string }
  | {
      status: "unsupported";
      device_id: DeviceId;
      action: BlockAction;
      detail: string;
    }
  | { status: "error"; device_id: DeviceId; action: BlockAction; detail: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isDeviceId(value: unknown): value is DeviceId {
  return typeof value === "string" && value.length > 0;
}

function isConnectionKind(value: unknown): value is ConnectionKind {
  return (
    value === "wifi24" ||
    value === "wifi5" ||
    value === "ethernet" ||
    value === "unknown"
  );
}

function isPresence(value: unknown): value is Presence {
  return value === "online" || value === "idle" || value === "unseen";
}

function isDeviceType(value: unknown): value is DeviceType {
  return (
    value === "phone" ||
    value === "tablet" ||
    value === "tv" ||
    value === "laptop" ||
    value === "router" ||
    value === "iot" ||
    value === "unknown"
  );
}

function isBlockState(value: unknown): value is BlockState {
  return value === "allowed" || value === "blocked" || value === "unknown";
}

function isDiscoverySource(value: unknown): value is DiscoverySource {
  return (
    value === "arp" ||
    value === "sweep" ||
    value === "mdns" ||
    value === "ssdp" ||
    value === "router_dhcp" ||
    value === "mock"
  );
}

function isBandwidthQuality(value: unknown): value is BandwidthQuality {
  return (
    value === "measured" || value === "estimated" || value === "unavailable"
  );
}

function parseDevice(raw: unknown): Device | null {
  if (!isRecord(raw) || !isDeviceId(raw.id) || typeof raw.ip !== "string") {
    return null;
  }
  if (
    typeof raw.friendly_name !== "string" ||
    !isDeviceType(raw.device_type) ||
    !isConnectionKind(raw.connection_kind) ||
    !isPresence(raw.presence) ||
    !isBlockState(raw.block_state) ||
    typeof raw.last_seen_at !== "number"
  ) {
    return null;
  }
  if (!Array.isArray(raw.sources) || !raw.sources.every(isDiscoverySource)) {
    return null;
  }
  return {
    id: raw.id,
    ip: raw.ip,
    mac: typeof raw.mac === "string" ? raw.mac : null,
    hostname: typeof raw.hostname === "string" ? raw.hostname : null,
    device_type: raw.device_type,
    friendly_name: raw.friendly_name,
    custom_name: typeof raw.custom_name === "string" ? raw.custom_name : null,
    vendor: typeof raw.vendor === "string" ? raw.vendor : null,
    connection_kind: raw.connection_kind,
    presence: raw.presence,
    block_state: raw.block_state,
    block_protected: raw.block_protected === true,
    last_seen_at: raw.last_seen_at,
    sources: raw.sources,
    signal_dbm: typeof raw.signal_dbm === "number" ? raw.signal_dbm : null,
    link_mode: typeof raw.link_mode === "string" ? raw.link_mode : null,
    rx_link_kbps: typeof raw.rx_link_kbps === "number" ? raw.rx_link_kbps : null,
    tx_link_kbps: typeof raw.tx_link_kbps === "number" ? raw.tx_link_kbps : null,
  };
}

function parseBandwidth(raw: unknown): BandwidthSample | null {
  if (!isRecord(raw) || !isDeviceId(raw.device_id)) {
    return null;
  }
  if (!isBandwidthQuality(raw.quality) || typeof raw.at !== "number") {
    return null;
  }
  return {
    device_id: raw.device_id,
    rx_bps: typeof raw.rx_bps === "number" ? raw.rx_bps : null,
    tx_bps: typeof raw.tx_bps === "number" ? raw.tx_bps : null,
    quality: raw.quality,
    at: raw.at,
  };
}

function parseWan(raw: unknown): WanHealthSample | null {
  if (raw === null) {
    return null;
  }
  if (!isRecord(raw)) {
    return null;
  }
  if (
    typeof raw.latency_ms !== "number" ||
    typeof raw.jitter_ms !== "number" ||
    typeof raw.at !== "number"
  ) {
    return null;
  }
  return {
    latency_ms: raw.latency_ms,
    jitter_ms: raw.jitter_ms,
    loss_pct: typeof raw.loss_pct === "number" ? raw.loss_pct : null,
    download_mbps:
      typeof raw.download_mbps === "number" ? raw.download_mbps : null,
    at: raw.at,
  };
}

function parseCapabilities(raw: unknown): DriverCapabilities | null {
  if (!isRecord(raw)) {
    return null;
  }
  if (
    typeof raw.list_clients !== "boolean" ||
    typeof raw.block !== "boolean" ||
    typeof raw.unblock !== "boolean" ||
    typeof raw.per_device_bandwidth !== "boolean" ||
    typeof raw.wifi_radio_toggle !== "boolean"
  ) {
    return null;
  }
  return {
    list_clients: raw.list_clients,
    block: raw.block,
    unblock: raw.unblock,
    per_device_bandwidth: raw.per_device_bandwidth,
    wifi_radio_toggle: raw.wifi_radio_toggle,
    requires_credentials:
      typeof raw.requires_credentials === "boolean"
        ? raw.requires_credentials
        : false,
    notes: typeof raw.notes === "string" ? raw.notes : "",
  };
}

function parseHealth(raw: unknown): DriverHealth | null {
  if (!isRecord(raw)) {
    return null;
  }
  if (typeof raw.ok !== "boolean" || typeof raw.driver !== "string") {
    return null;
  }
  return {
    ok: raw.ok,
    driver: raw.driver,
    detail: typeof raw.detail === "string" ? raw.detail : "",
  };
}

function parseRouterView(raw: unknown): RouterView | null {
  if (
    !isRecord(raw) ||
    typeof raw.host !== "string" ||
    typeof raw.username !== "string" ||
    typeof raw.has_password !== "boolean" ||
    typeof raw.authenticated !== "boolean" ||
    typeof raw.detail !== "string" ||
    typeof raw.admin_url !== "string"
  ) {
    return null;
  }
  return {
    host: raw.host,
    username: raw.username,
    has_password: raw.has_password,
    authenticated: raw.authenticated,
    detail: raw.detail,
    admin_url: raw.admin_url,
  };
}

export function parseSnapshot(raw: unknown): Snapshot | null {
  if (!isRecord(raw) || !Array.isArray(raw.devices) || !Array.isArray(raw.bandwidth)) {
    return null;
  }
  if (typeof raw.driver !== "string" || typeof raw.at !== "number") {
    return null;
  }
  const caps = parseCapabilities(raw.capabilities);
  const health = parseHealth(raw.health);
  const router = parseRouterView(raw.router);
  if (!caps || !health || !router) {
    return null;
  }
  const devices: Device[] = [];
  for (const item of raw.devices) {
    const device = parseDevice(item);
    if (device) {
      devices.push(device);
    }
  }
  const bandwidth: BandwidthSample[] = [];
  for (const item of raw.bandwidth) {
    const sample = parseBandwidth(item);
    if (sample) {
      bandwidth.push(sample);
    }
  }
  return {
    devices,
    bandwidth,
    wan: parseWan(raw.wan),
    capabilities: caps,
    health,
    driver: raw.driver,
    at: raw.at,
    router,
  };
}

export function parseRouterLoginResult(
  raw: unknown,
): { ok: boolean; detail: string; snapshot: Snapshot } | null {
  if (!isRecord(raw) || typeof raw.ok !== "boolean" || typeof raw.detail !== "string") {
    return null;
  }
  const snapshot = parseSnapshot(raw.snapshot);
  if (!snapshot) {
    return null;
  }
  return { ok: raw.ok, detail: raw.detail, snapshot };
}

export function displayName(device: Device): string {
  return device.custom_name ?? device.friendly_name;
}

export function parseDeviceNameResult(raw: unknown): Snapshot | null {
  return isRecord(raw) ? parseSnapshot(raw.snapshot) : null;
}

export function parseBlockDeviceResult(
  raw: unknown,
): { result: BlockResult; snapshot: Snapshot } | null {
  const result = parseBlockResult(raw);
  const snapshot = isRecord(raw) ? parseSnapshot(raw.snapshot) : null;
  return result && snapshot ? { result, snapshot } : null;
}

function parseBlockResult(raw: unknown): BlockResult | null {
  if (!isRecord(raw) || !isDeviceId(raw.device_id)) {
    return null;
  }
  if (raw.action !== "block" && raw.action !== "unblock") {
    return null;
  }
  if (
    raw.status !== "ok" &&
    raw.status !== "unsupported" &&
    raw.status !== "error"
  ) {
    return null;
  }
  return {
    status: raw.status,
    device_id: raw.device_id,
    action: raw.action,
    detail: typeof raw.detail === "string" ? raw.detail : "",
  };
}