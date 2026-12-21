"use client";
import Link from "next/link";
import {
  Building2,
  LayoutGrid,
  Settings,
  UserRound,
  Info,
  Menu,
  X,
  LogOut,
} from "lucide-react";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { request } from "../[step]/api";
import Identity from "./identity";
import "../dashboard/dashboard.css";

export function Logout() {
  const router = useRouter();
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
            router.replace("/login");
          } catch {
            setError(true);
            setPending(false);
          }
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
  const items = [
    { label: "Workspace", href: "/posters/new", id: "create", icon: null },
    { label: "Dashboard", href: dashboard, id: "dashboard", icon: LayoutGrid },
    { label: "Business", href: "/business", id: "business", icon: Building2 },
    { label: "Settings", href: "/account", id: "settings", icon: Settings },
    { label: "About", href: "/about", id: "about", icon: Info },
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
          {items.map(({ label, href, id, icon: Icon }) => (
            <Link
              key={id}
              href={href}
              aria-current={active === id ? "page" : undefined}
              onClick={() => setOpen(false)}
            >
              {Icon && <Icon size={16} />}
              {label}
            </Link>
          ))}
        </nav>
        <div className="workspace-account">
          {user && (
            <details className="account-menu">
              <summary aria-label="User profile">
                <span className="account-avatar">
                  <UserRound size={16} />
                </span>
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
