import { useState } from "react";

import { postBlock, putDeviceName } from "../api";
import {
  displayName,
  type BandwidthSample,
  type Device,
  type DriverCapabilities,
  type Snapshot,
} from "../domain";
import { ActivityChart } from "./ActivityChart";
import {
  BlockBadge,
  ConnectionBadge,
  DeviceTypeBadge,
  PresenceBadge,
  SourceBadges,
} from "./Badges";

function _fmtKbps(value: number | null): string {
  if (value === null) {
    return "n/a";
  }
  if (value >= 1000) {
    return `${(value / 1000).toFixed(0)} Mbps`;
  }
  return `${value} kbps`;
}

function _isPrivateMac(mac: string | null): boolean {
  if (mac === null || mac.length < 2) {
    return false;
  }
  return (parseInt(mac[1], 16) & 0b0010) !== 0;
}

export function DeviceCard({
  device,
  bandwidth,
  capabilities,
  onSnapshot,
}: {
  device: Device;
  bandwidth: BandwidthSample | undefined;
  capabilities: DriverCapabilities;
  onSnapshot: (snapshot: Snapshot) => void;
}) {
  const [pending, setPending] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [draftName, setDraftName] = useState(displayName(device));
  const [message, setMessage] = useState<string | null>(null);
  const blocked = device.block_state === "blocked";
  const nextAction = blocked ? "unblock" : "block";
  const driverAllows = blocked ? capabilities.unblock : capabilities.block;
  const protectedFromBlock = device.block_protected && !blocked;
  const disabledReason = !driverAllows
    ? capabilities.notes || "Driver cannot enforce block"
    : protectedFromBlock
      ? "Blocking this computer or the router is disabled"
      : device.mac
        ? null
        : "MAC required for router filter";
  const title = displayName(device);

  async function toggle() {
    if (disabledReason !== null || pending) {
      return;
    }
    setPending(true);
    setMessage(null);
    try {
      const { result, snapshot } = await postBlock({
        deviceId: device.id,
        action: nextAction,
      });
      onSnapshot(snapshot);
      switch (result.status) {
        case "ok":
          break;
        case "unsupported":
          setMessage(result.detail || "Unsupported on this driver");
          break;
        case "error":
          setMessage(result.detail || "Block request failed");
          break;
        default: {
          const _exhaustive: never = result;
          return _exhaustive;
        }
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "request failed");
    } finally {
      setPending(false);
    }
  }

  function startRename() {
    setDraftName(title);
    setRenaming(true);
    setMessage(null);
  }

  async function saveName(next: string | null) {
    if (pending) {
      return;
    }
    setPending(true);
    setMessage(null);
    try {
      const snapshot = await putDeviceName({ deviceId: device.id, name: next });
      onSnapshot(snapshot);
      setRenaming(false);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "rename failed");
    } finally {
      setPending(false);
    }
  }

  const quality = bandwidth?.quality ?? "unavailable";

  return (
    <article className={`device-card presence-${device.presence}`}>
      <div className="device-top">
        <div className="device-title">
          {renaming ? (
            <form
              className="rename-form"
              onSubmit={(event) => {
                event.preventDefault();
                void saveName(draftName);
              }}
            >
              <input
                autoFocus
                value={draftName}
                maxLength={64}
                placeholder={device.friendly_name}
                aria-label="Device name"
                disabled={pending}
                onChange={(event) => setDraftName(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Escape") {
                    setRenaming(false);
                  }
                }}
              />
              <div className="rename-actions">
                <button type="submit" className="btn rename-save" disabled={pending}>
                  {pending ? "Saving…" : "Save"}
                </button>
                <button
                  type="button"
                  className="btn ghost"
                  disabled={pending}
                  onClick={() => setRenaming(false)}
                >
                  Cancel
                </button>
                {device.custom_name ? (
                  <button
                    type="button"
                    className="btn ghost"
                    disabled={pending}
                    onClick={() => {
                      void saveName(null);
                    }}
                  >
                    Reset
                  </button>
                ) : null}
              </div>
            </form>
          ) : (
            <>
              <div className="name-row">
                <h3>{title}</h3>
                <button
                  type="button"
                  className="btn ghost name-edit"
                  onClick={startRename}
                  title="Edit device name"
                >
                  Edit
                </button>
              </div>
              {device.custom_name ? (
                <p className="muted discovered">Discovered as {device.friendly_name}</p>
              ) : null}
              <p className="mono meta">
                {device.ip}
                {device.mac ? ` · ${device.mac}` : ""}
              </p>
            </>
          )}
        </div>
        <PresenceBadge presence={device.presence} />
      </div>

      <div className="badge-row">
        <ConnectionBadge kind={device.connection_kind} />
        <DeviceTypeBadge type={device.device_type} />
        <BlockBadge state={device.block_state} />
        {device.vendor ? <span className="badge vendor">{device.vendor}</span> : null}
        {_isPrivateMac(device.mac) ? (
          <span className="badge vendor" title="Locally administered (randomized) MAC">
            Private MAC
          </span>
        ) : null}
        {device.link_mode ? (
          <span className="badge vendor">{device.link_mode}</span>
        ) : null}
      </div>

      <dl className="device-details">
        <div>
          <dt>Hostname</dt>
          <dd className="mono">{device.hostname ?? "—"}</dd>
        </div>
        <div>
          <dt>Signal</dt>
          <dd>
            {device.signal_dbm === null ? "—" : `${device.signal_dbm} dBm`}
          </dd>
        </div>
        <div>
          <dt>Link rate</dt>
          <dd>
            {device.rx_link_kbps === null && device.tx_link_kbps === null
              ? "—"
              : `↓ ${_fmtKbps(device.rx_link_kbps)} · ↑ ${_fmtKbps(device.tx_link_kbps)}`}
          </dd>
        </div>
      </dl>

      <SourceBadges sources={device.sources} />

      <ActivityChart sample={bandwidth} />
      <div className="bw-row">
        <span className="muted">Traffic quality</span>
        <span className={`bw-quality quality-${quality}`}>{quality}</span>
      </div>

      <div className="card-actions">
        <button
          type="button"
          className={blocked ? "btn restore" : "btn block"}
          disabled={pending || disabledReason !== null}
          title={disabledReason ?? "Toggle router-enforced internet access"}
          onClick={() => {
            void toggle();
          }}
        >
          {pending && !renaming
            ? "Working…"
            : protectedFromBlock
              ? "This device"
              : blocked
                ? "Restore access"
                : "Block internet"}
        </button>
        {!driverAllows ? (
          <span className="degrade-hint">Router block unavailable</span>
        ) : null}
      </div>
      {message ? <p className="card-message">{message}</p> : null}
    </article>
  );
}
