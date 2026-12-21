"use client";
import { useState, useEffect, useCallback, useRef } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Plus,
  Building2,
  MapPin,
  Star,
  ArrowUpRight,
  ArrowLeft,
  Trash2,
  Pencil,
  Phone,
  Mail,
  ImagePlus,
  Check,
} from "lucide-react";
import { request, ApiError } from "../[step]/api";
import {
  api,
  details,
  Detail,
  Profile,
  Row,
  imageUrl,
  kinds,
  explain,
} from "./api";
import Editor, { Edit } from "./editor";
import WorkspaceHeader from "../components/workspace-header";
import "./dashboard.css";

import { Logo, address } from "./profile";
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
  const [edit, setEdit] = useState<Edit>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const locked = useRef(false);
  const fail = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.code === "invalid_session") {
        setUser("");
        router.replace("/login");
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
    setEdit(undefined);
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
  function remove(item: Row, group: string, label: string) {
    const impact =
      group === ""
        ? " All poster drafts, branches, contacts and brand assets will also be deleted."
        : group === "branches"
          ? " This will also delete its branch-specific contacts."
          : "";
    if (
      !window.confirm(
        "Delete " + label + "?" + impact + " This cannot be undone.",
      )
    )
      return;
    const path = "/" + id + (group ? "/" + group + "/" + item.id : "");
    void action(
      () => api(path, "DELETE", undefined, item.updated_at),
      "Deleted successfully.",
      group ? undefined : 0,
    );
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
  const editButtons = (item: Row, group: string, label: string, open: Edit) => (
    <div className="tools">
      <button aria-label={"Edit " + label} onClick={() => setEdit(open)}>
        <Pencil />
      </button>
      <button
        className="danger"
        disabled={saving}
        aria-label={"Delete " + label}
        onClick={() => remove(item, group, label)}
      >
        <Trash2 />
      </button>
    </div>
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
          <p role="status">Loading your businesses…</p>
        ) : !user ? null : !id && !businessOnly ? (
          <Studio user={user} first={profiles} page={page} />
        ) : !id ? (
          <>
            <div id="businesses" className="row heading">
              <div>
                <h1>Business management</h1>
                <p>Manage profiles, locations, and brand assets.</p>
              </div>
              <button
                className="solid"
                onClick={() => setEdit({ type: "business" })}
              >
                <Plus />
                Add business
              </button>
            </div>
            {!profiles.length && !error ? (
              <section className="empty">
                <Building2 size={44} />
                <h2>Add your first business</h2>
                <p>
                  Keep your locations, contact details and brand images
                  together.
                </p>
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
                      <span>
                        <MapPin size={16} />
                        {p.branch_count}{" "}
                        {p.branch_count === 1 ? "branch" : "branches"}
                      </span>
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
            <section className="profile">
              <div className="row">
                <div className="identity">
                  <Logo b={b} />
                  <div>
                    <h1>{b.name}</h1>
                    <p>{b.category}</p>
                  </div>
                </div>
                <div className="tools">
                  {star(b)}
                  {editButtons(b, "", "business", {
                    type: "business",
                    item: b,
                  })}
                </div>
              </div>
              {b.description && <p>{b.description}</p>}
              <div className="info">
                {address(b) && (
                  <span>
                    <MapPin />
                    {address(b)}
                  </span>
                )}
                {b.email && (
                  <span>
                    <Mail />
                    {b.email}
                  </span>
                )}
                {b.website && (
                  <a href={b.website} rel="noopener noreferrer" target="_blank">
                    {b.website}
                    <ArrowUpRight size={15} />
                  </a>
                )}
              </div>
            </section>
            <div className="columns">
              <div>
                <section>
                  <div className="row">
                    <h2>Branches</h2>
                    <button onClick={() => setEdit({ type: "branch" })}>
                      <Plus />
                      Add branch
                    </button>
                  </div>
                  {!detail.branches.length && (
                    <p>
                      No branches yet. Your primary address is saved separately.
                    </p>
                  )}
                  {detail.branches.map((x) => (
                    <div className="line" key={x.id}>
                      <div>
                        <h3>
                          {x.name}{" "}
                          {x.is_primary && (
                            <span className="badge">Primary</span>
                          )}
                        </h3>
                        <p>{address(x)}</p>
                        <p>{x.email}</p>
                        <p>{x.description}</p>
                        {!x.is_primary && (
                          <button
                            disabled={saving}
                            onClick={() =>
                              void action(
                                () =>
                                  api(
                                    "/" + id + "/branches/" + x.id,
                                    "PATCH",
                                    { is_primary: true },
                                    x.updated_at,
                                  ),
                                "Primary branch changed.",
                              )
                            }
                          >
                            Make primary
                          </button>
                        )}
                      </div>
                      {editButtons(x, "branches", x.name, {
                        type: "branch",
                        item: x,
                      })}
                    </div>
                  ))}
                </section>
                <section>
                  <div className="row">
                    <h2>Contacts</h2>
                    <button onClick={() => setEdit({ type: "contact" })}>
                      <Plus />
                      Add contact
                    </button>
                  </div>
                  {!detail.contacts.length && (
                    <p>
                      Add phone numbers or emails for this business or one of
                      its branches.
                    </p>
                  )}
                  {detail.contacts.map((x) => (
                    <div className="line" key={x.id}>
                      <div>
                        <h3>
                          {x.type === "email" ? <Mail /> : <Phone />}
                          {x.value}{" "}
                          {x.is_primary && (
                            <span className="badge">Primary</span>
                          )}
                        </h3>
                        <p>
                          {[
                            x.label,
                            x.branch_id
                              ? detail.branches.find(
                                  (y) => y.id === x.branch_id,
                                )?.name
                              : "Entire business",
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </p>
                        <p>{x.description}</p>
                      </div>
                      {editButtons(x, "contacts", x.value, {
                        type: "contact",
                        item: x,
                      })}
                    </div>
                  ))}
                </section>
              </div>
              <section>
                <div className="row">
                  <h2>Brand assets</h2>
                  <button
                    onClick={() =>
                      setEdit({ type: "asset", kind: "reference" })
                    }
                  >
                    <ImagePlus />
                    Upload
                  </button>
                </div>
                {!detail.assets.length && (
                  <p>Upload a logo, a secondary logo or a reference image.</p>
                )}
                {detail.assets.map((x) => (
                  <div className="line asset" key={x.id}>
                    <a
                      href={imageUrl(id, x.id)}
                      target="_blank"
                      rel="noreferrer"
                    >
                      <img
                        className="thumb"
                        src={imageUrl(id, x.id)}
                        alt={kinds[x.kind]}
                      />
                    </a>
                    <div>
                      <h3>{kinds[x.kind]}</h3>
                      {x.kind !== "reference" && (
                        <button
                          onClick={() =>
                            setEdit({ type: "asset", kind: x.kind })
                          }
                        >
                          Replace
                        </button>
                      )}
                    </div>
                    <button
                      className="danger"
                      aria-label={"Delete " + kinds[x.kind]}
                      onClick={() => remove(x, "assets", kinds[x.kind])}
                    >
                      <Trash2 />
                    </button>
                  </div>
                ))}
              </section>
            </div>
          </>
        ) : null}
        {edit && user && (
          <Editor
            edit={edit}
            id={id}
            branches={detail?.branches || []}
            close={() => setEdit(undefined)}
            saved={saved}
          />
        )}
      </div>
    </main>
  );
}
