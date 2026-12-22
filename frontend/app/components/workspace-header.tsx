"use client";
import Link from "next/link";
import { Menu, X, LogOut } from "lucide-react";
import { useEffect, useState } from "react";
import { leaveWorkspace, resetSession, watchSession } from "./session";
import { ApiError, request } from "../[step]/api";
import Avatar from "./avatar";
import Identity from "./identity";
import "../dashboard/dashboard.css";

export function Logout() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(false);
  return (
    <>
      <button
        disabled={pending}
        onClick={async () => {
          if (!confirm("Sign out of PosterAI?")) return;
          setPending(true);
          try {
            await request("logout", {});
          } catch (e) {
            if (!(e instanceof ApiError && e.code === "invalid_session")) {
              setError(true);
              setPending(false);
              return;
            }
          }
          resetSession(false);
          leaveWorkspace();
        }}
      >
        <LogOut />
        Sign out
      </button>
      {error && <p role="alert">Sign out failed. Try again.</p>}
    </>
  );
}

export default function WorkspaceHeader({
  active,
  user,
  dashboard = "/dashboard",
}: {
  active?: string;
  user?: string;
  dashboard?: string;
}) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    let active = true;
    const stop = watchSession(async () => {
      if (!user) return;
      try {
        const current = await request("me");
        if (active && current.username !== user) leaveWorkspace("/dashboard");
      } catch (e) {
        if (active && e instanceof ApiError && e.code === "invalid_session")
          leaveWorkspace();
      }
    });
    return () => {
      active = false;
      stop();
    };
  }, [user]);

  const items = [
    { label: "Workspace", href: "/posters/new", id: "create" },
    { label: "Dashboard", href: dashboard, id: "dashboard" },
    { label: "Business", href: "/business", id: "business" },
    { label: "Settings", href: "/account", id: "settings" },
    { label: "About", href: "/about", id: "about" },
  ];
  return (
    <header
      className="workspace-header"
      onKeyDown={(e) => {
        if (e.key === "Escape") setOpen(false);
      }}
    >
      <div className="wrap workspace-header-inner">
        <Link className="wordmark" href="/dashboard">
          <Identity />
        </Link>
        <button
          className="menu-toggle"
          aria-label="Navigation"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          {open ? <X /> : <Menu />}
        </button>
        <nav className="workspace-nav" data-open={open} aria-label="Workspace">
          {items.map(({ label, href, id }) => (
            <Link
              key={id}
              href={href}
              aria-current={active === id ? "page" : undefined}
              onClick={() => setOpen(false)}
            >
              {label}
            </Link>
          ))}
        </nav>
        <div className="workspace-account">
          {user && (
            <details className="account-menu">
              <summary aria-label="User profile">
                <Avatar user={user} />
                <span className="account-name">{user}</span>
              </summary>
              <div>
                <strong>{user}</strong>
                <Link href="/account">My account</Link>
                <Logout />
              </div>
            </details>
          )}
        </div>
      </div>
    </header>
  );
}
