import {
  type BlockAction,
  type BlockResult,
  type DeviceId,
  type Snapshot,
  parseBlockDeviceResult,
  parseDeviceNameResult,
  parseRouterLoginResult,
  parseSnapshot,
} from "./domain";

export async function fetchSnapshot(): Promise<Snapshot> {
  const response = await fetch("/api/snapshot");
  if (!response.ok) {
    throw new Error(`snapshot failed: ${response.status}`);
  }
  const raw: unknown = await response.json();
  const snapshot = parseSnapshot(raw);
  if (!snapshot) {
    throw new Error("snapshot payload failed validation");
  }
  return snapshot;
}

export async function putDeviceName(args: {
  deviceId: DeviceId;
  name: string | null;
}): Promise<Snapshot> {
  const response = await fetch(
    `/api/devices/${encodeURIComponent(args.deviceId)}/name`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: args.name }),
    },
  );
  const raw: unknown = await response.json();
  const snapshot = parseDeviceNameResult(raw);
  if (!snapshot) {
    throw new Error(`rename failed (${response.status})`);
  }
  return snapshot;
}

export async function postBlock(args: {
  deviceId: DeviceId;
  action: BlockAction;
}): Promise<{ result: BlockResult; snapshot: Snapshot }> {
  const response = await fetch(
    `/api/devices/${encodeURIComponent(args.deviceId)}/block`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: args.action }),
    },
  );
  const raw: unknown = await response.json();
  const parsed = parseBlockDeviceResult(raw);
  if (!parsed) {
    throw new Error(`block failed (${response.status})`);
  }
  return parsed;
}

type RouterLoginResult = { ok: boolean; detail: string; snapshot: Snapshot };

async function parseRouterResponse(response: Response): Promise<RouterLoginResult> {
  const raw: unknown = await response.json();
  const parsed = parseRouterLoginResult(raw);
  if (!parsed) {
    throw new Error(`router response invalid (${response.status})`);
  }
  return parsed;
}

export async function postRouterLogin(args: {
  host: string;
  username: string;
  password: string;
}): Promise<RouterLoginResult> {
  const response = await fetch("/api/router/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...args, persist: true }),
  });
  return parseRouterResponse(response);
}

export async function postRouterLogout(): Promise<RouterLoginResult> {
  return parseRouterResponse(await fetch("/api/router/logout", { method: "POST" }));
}
