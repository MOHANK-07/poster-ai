"use client";
import Link from "next/link";
import { Menu, X } from "lucide-react";
import { useState } from "react";
import Identity from "./identity";
import "../dashboard/dashboard.css";

export default function WorkspaceHeader({ active }: { active: string }) {
  const [open, setOpen] = useState(false);
  const items = [
    { label: "Workspace", href: "/", id: "create" },
    { label: "Dashboard", href: "/dashboard", id: "dashboard" },
    { label: "Business", href: "/business", id: "business" },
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
        <Link className="wordmark" href="/">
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
      </div>
    </header>
  );
}
