import { useState } from "react";
import type { FormEvent } from "react";

import { postRouterLogin, postRouterLogout } from "../api";
import type { RouterView, Snapshot } from "../domain";

type RouterLoginProps = {
  router: RouterView;
  onSnapshot: (snapshot: Snapshot) => void;
};

export function RouterLogin({ router, onSnapshot }: RouterLoginProps) {
  const [host, setHost] = useState(router.host);
  const [username, setUsername] = useState(router.username);
  const [password, setPassword] = useState("");
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const authenticated = router.authenticated;

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setMessage(null);
    try {
      const result = await postRouterLogin({ host, username, password });
      onSnapshot(result.snapshot);
      setMessage(result.detail || "Username or password is wrong");
      if (result.ok) {
        setPassword("");
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "login failed");
    } finally {
      setPending(false);
    }
  }

  async function onLogout() {
    setPending(true);
    setMessage(null);
    try {
      const result = await postRouterLogout();
      onSnapshot(result.snapshot);
      setMessage(result.detail);
      setPassword("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "logout failed");
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="panel login-panel">
      <header className="panel-head row">
        <div>
          <h2>Router login</h2>
          <p>
            Use the same credentials as{" "}
            <a
              className="inline-link"
              href={router.admin_url}
              target="_blank"
              rel="noreferrer"
            >
              {router.admin_url}
            </a>
            . Sign-in supports ZTE F670L admin sessions.
          </p>
        </div>
        <span className={`auth-pill ${authenticated ? "on" : "off"}`}>
          {authenticated ? "Signed in" : "Not signed in"}
        </span>
      </header>

      <form className="login-form" onSubmit={onSubmit}>
        <label className="field">
          <span>Host</span>
          <input
            value={host}
            onChange={(event) => setHost(event.target.value)}
            autoComplete="url"
            spellCheck={false}
            disabled={pending}
          />
        </label>
        <label className="field">
          <span>Username</span>
          <input
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            autoComplete="username"
            spellCheck={false}
            disabled={pending}
          />
        </label>
        <label className="field">
          <span>Password</span>
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            placeholder={router.has_password ? "••••••••" : "Router admin password"}
            disabled={pending}
            required={!authenticated}
          />
        </label>
        <div className="login-actions">
          <button type="submit" className="btn block" disabled={pending || !password}>
            {pending ? "Checking…" : authenticated ? "Re-check login" : "Sign in"}
          </button>
          {authenticated ? (
            <button
              type="button"
              className="btn restore"
              disabled={pending}
              onClick={() => {
                void onLogout();
              }}
            >
              Sign out
            </button>
          ) : null}
        </div>
      </form>
      {message ? (
        <p className={`card-message ${authenticated ? "ok" : ""}`}>{message}</p>
      ) : null}
    </section>
  );
}
