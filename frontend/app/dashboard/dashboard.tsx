"use client";
import { useState, useEffect, useCallback, useRef } from "react";
import Link from "next/link";
import { leaveWorkspace } from "../components/session";
import { useRouter } from "next/navigation";
import {
  Plus,
  Building2,
  Star,
  ArrowUpRight,
  ArrowLeft,
  Check,
} from "lucide-react";
import { request, ApiError } from "../[step]/api";
import { api, details, Detail, Profile, explain } from "./api";
import Editor from "./editor";
import WorkspaceHeader from "../components/workspace-header";
import "./dashboard.css";

import { Logo } from "./profile";
import Studio from "../posters/studio";
import "../posters/posters.css";

export default function Dashboard({
  id,
  businessOnly = false,
}: {
  id: number;
  businessOnly?: boolean;
}) {
  const router = useRouter();
  const [user, setUser] = useState("");
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [page, setPage] = useState(0);
  const [detail, setDetail] = useState<Detail>();
  const [pending, setPending] = useState(true);
  const [edit, setEdit] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const locked = useRef(false);
  const fail = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.code === "invalid_session") {
        setUser("");
        leaveWorkspace();
        return;
      }
      setError(explain(e));
    },
    [router],
  );
  const load = useCallback(async () => {
    setPending(true);
    setError("");
    try {
      const identity = await request("me");
      setUser(identity.username);
      if (id) setDetail(await details(id));
      else
        setProfiles(await api<Profile[]>("?offset=" + page * 12 + "&limit=13"));
    } catch (e) {
      fail(e);
    } finally {
      setPending(false);
    }
  }, [id, page, fail]);
  useEffect(() => {
    const flash = sessionStorage.getItem("businessNotice");
    if (flash) setNotice(flash);
    sessionStorage.removeItem("businessNotice");
    void load();
  }, [load]);
  function saved(message: string, created?: number) {
    setEdit(false);
    if (created !== undefined && created !== id) {
      sessionStorage.setItem("businessNotice", message);
      router.push(created ? "/dashboard/" + created : "/business");
      return;
    }
    setNotice(message);
    void load();
  }
  async function action(
    fn: () => Promise<unknown>,
    message: string,
    next?: number,
  ) {
    if (locked.current) return;
    locked.current = true;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await fn();
      saved(message, next);
    } catch (e) {
      fail(e);
    } finally {
      locked.current = false;
      setSaving(false);
    }
  }
  const star = (b: Profile) =>
    b.is_default ? (
      <span className="badge">
        <Star size={14} fill="currentColor" />
        Default
      </span>
    ) : (
      <button
        disabled={saving}
        onClick={() =>
          void action(
            () => api("/" + b.id + "/default", "PATCH"),
            "Default business updated.",
            id ? undefined : page ? b.id : undefined,
          )
        }
      >
        <Star />
        Set default
      </button>
    );
  const b = detail?.business;
  return (
    <main className="workspace">
      <WorkspaceHeader
        active={id || businessOnly ? "business" : "dashboard"}
        user={user}
      />
      <div className="wrap body">
        {error && (
          <div className="feedback" role="alert">
            {error} <button onClick={() => void load()}>Retry</button>{" "}
            <Link href="/business">All businesses</Link>
          </div>
        )}
        {notice && (
          <div className="feedback" role="status">
            <Check />
            {notice}
            <button aria-label="Dismiss" onClick={() => setNotice("")}>
              Dismiss
            </button>
          </div>
        )}
        {pending ? (
          <p role="status">Loading…</p>
        ) : !user ? null : !id && !businessOnly ? (
          <Studio />
        ) : edit ? (
          <Editor saved={saved} cancel={() => setEdit(false)} />
        ) : !id ? (
          <>
            <div id="businesses" className="row heading">
              <div>
                <h1>Business management</h1>
                <p>Choose the default company for your workspace.</p>
              </div>
              <button className="solid" onClick={() => setEdit(true)}>
                <Plus />
                Add business
              </button>
            </div>
            {!profiles.length && !error ? (
              <section className="empty">
                <Building2 size={44} />
                <h2>Add your first business</h2>
                <p>Save your company information and logo.</p>
              </section>
            ) : (
              <div className="cards">
                {profiles.slice(0, 12).map((p) => (
                  <article key={p.id}>
                    <div className="row">
                      <Logo b={p} />
                      {star(p)}
                    </div>
                    <Link className="name" href={"/dashboard/" + p.id}>
                      {p.name}
                    </Link>
                    <p>{p.category || p.city || "Business profile"}</p>
                    <div className="row bottom">
                      <Link href={"/dashboard/" + p.id}>
                        Manage <ArrowUpRight size={16} />
                      </Link>
                    </div>
                  </article>
                ))}
              </div>
            )}
            <div className="tools pager">
              {page > 0 && (
                <button onClick={() => setPage(page - 1)}>Previous</button>
              )}
              {profiles.length > 12 && (
                <button onClick={() => setPage(page + 1)}>Next</button>
              )}
            </div>
          </>
        ) : b && detail ? (
          <>
            <Link className="back" href="/business">
              <ArrowLeft size={16} />
              All businesses
            </Link>
            <Editor detail={detail} saved={saved} />
          </>
        ) : null}
      </div>
    </main>
  );
}
