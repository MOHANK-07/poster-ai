"use client";
import { useState, useEffect } from "react";
import { Eye, EyeOff } from "lucide-react";
import { useRouter } from "next/navigation";
import { request } from "../[step]/api";
import { explain } from "../dashboard/api";
import Link from "next/link";
import Avatar from "./avatar";
import WorkspaceHeader from "./workspace-header";

function PasswordField({ label, name }: { label: string; name: string }) {
  const [visible, setVisible] = useState(false);
  return (
    <label>
      {label}
      <span className="secret-field">
        <input
          required
          name={name}
          type={visible ? "text" : "password"}
          autoComplete={
            name === "current_password" ? "current-password" : "new-password"
          }
          maxLength={name === "current_password" ? 254 : 128}
        />
        <button
          type="button"
          aria-label={(visible ? "Hide " : "Show ") + label}
          onClick={() => setVisible(!visible)}
        >
          {visible ? <EyeOff /> : <Eye />}
        </button>
      </span>
    </label>
  );
}
export default function Settings({
  changePassword = false,
}: {
  changePassword?: boolean;
}) {
  const router = useRouter();
  const [user, setUser] = useState<{ username: string; email: string }>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    request("me")
      .then(setUser)
      .catch(() => router.replace("/login"));
  }, [router]);
  return (
    <main className="workspace">
      <WorkspaceHeader active="settings" user={user?.username} />
      <div className="wrap body stack narrow">
        {!user ? (
          <p role="status">Loading account…</p>
        ) : !changePassword ? (
          <>
            <h1>Settings</h1>
            <section className="stack">
              <h2>Profile</h2>
              <Avatar user={user.username} editable />
              <dl className="profile-details">
                <div>
                  <dt>Username</dt>
                  <dd>{user.username}</dd>
                </div>
                <div>
                  <dt>Email address</dt>
                  <dd>{user.email}</dd>
                </div>
              </dl>
            </section>
            <section className="stack">
              <div>
                <h2>Password and Security</h2>
                <p>
                  Keep your account secure by updating your password regularly.
                </p>
              </div>
              <Link className="primary" href="/account/change-password">
                Change Password
              </Link>
            </section>
          </>
        ) : (
          <>
            <h1>Change Password</h1>
            <section>
              <p>
                Use 12–128 characters with uppercase and lowercase letters and a
                number.
              </p>
              <form
                className="stack"
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (busy) return;
                  const form = e.currentTarget;
                  const data = Object.fromEntries(new FormData(form)) as Record<
                    string,
                    string
                  >;
                  setError("");
                  setNotice("");
                  if (
                    !/^(?=.*[A-Z])(?=.*[a-z])(?=.*\d).{12,128}$/.test(
                      data.password,
                    )
                  ) {
                    setError("Check the new password requirements.");
                    return;
                  }
                  if (data.password !== data.confirm_password) {
                    setError("Passwords must match.");
                    return;
                  }
                  setBusy(true);
                  try {
                    const result = await request("change-password", data);
                    form.reset();
                    setNotice(result.message);
                  } catch (err) {
                    setError(explain(err));
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                <PasswordField
                  name="current_password"
                  label="Current password"
                />
                <PasswordField name="password" label="New password" />
                <PasswordField
                  name="confirm_password"
                  label="Confirm new password"
                />
                {error && <p role="alert">{error}</p>}
                {notice && <p role="status">{notice}</p>}
                <div className="tools">
                  <button disabled={busy} className="solid">
                    {busy ? "Updating…" : "Save Changes"}
                  </button>
                  <Link href="/account">
                    {notice ? "Back to Settings" : "Cancel"}
                  </Link>
                </div>
              </form>
            </section>
          </>
        )}
      </div>
    </main>
  );
}
