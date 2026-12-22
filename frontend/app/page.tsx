import Identity from "./components/identity";
import Link from "next/link";
import { Database, RefreshCw, Server } from "lucide-react";

export const dynamic = "force-dynamic";

async function health() {
  let url: URL;
  try {
    const base = new URL(process.env.API_BASE_URL?.trim() ?? "");
    if (
      !["http:", "https:"].includes(base.protocol) ||
      base.username ||
      base.password ||
      base.pathname !== "/" ||
      base.search ||
      base.hash
    )
      return "configuration";
    url = new URL("/api/health", base);
  } catch {
    return "configuration";
  }
  try {
    const response = await fetch(url, {
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    const data = await response.json();
    if (response.ok && data.status === "ok" && data.database === "connected")
      return "healthy";
    if (response.status === 503 && data.database === "unavailable")
      return "degraded";
  } catch {
    // The API may still be starting.
  }
  return "unknown";
}

export default async function Home() {
  const state = await health();
  const services = [
    {
      name: "PosterAI",
      icon: Server,
      status:
        state === "configuration"
          ? "Not configured"
          : state === "unknown"
            ? "Unreachable"
            : "Online",
    },
    {
      name: "Your workspace",
      icon: Database,
      status: {
        healthy: "Connected",
        degraded: "Unavailable",
        unknown: "Unknown",
        configuration: "Unknown",
      }[state],
    },
  ];

  return (
    <main className="status-page">
      <section className="status-shell">
        <header>
          <div className="status-brand">
            <Identity />
          </div>
          <h1>System status</h1>
          <p>Check that your workspace is available.</p>
        </header>
        <div className="status-panel">
          {services.map(({ name, icon: Icon, status }) => (
            <div key={name} className="status-row">
              <Icon size={19} aria-hidden /> {name}
              <span>
                <span
                  className={`size-2 rounded-full ${["Online", "Connected"].includes(status) ? "bg-emerald-500" : "bg-amber-500"}`}
                />
                {status}
              </span>
            </div>
          ))}
          {state === "configuration" && (
            <p role="alert" className="pt-4 text-sm">
              PosterAI needs attention. Please contact your administrator.
            </p>
          )}
          <form action="/">
            <button>
              <RefreshCw size={16} aria-hidden /> Check again
            </button>
            <Link href="/login">Sign in</Link>
          </form>
        </div>
      </section>
    </main>
  );
}
