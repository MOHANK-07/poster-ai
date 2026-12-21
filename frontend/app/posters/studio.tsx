import { useSearchParams } from "next/navigation";
import DownloadPNG from "./download";
import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowUpRight,
  FilePenLine,
  Plus,
  Images,
  CheckCircle,
  CircleAlert,
  Building2,
} from "lucide-react";
import { apiOrigin } from "../[step]/api";
import { explain, Profile } from "../dashboard/api";
import { formats, profiles, posters, Summary } from "./api";

export default function Studio({
  user,
  first,
  page,
}: {
  user: string;
  first: Profile[];
  page: number;
}) {
  const preferred = Number(useSearchParams().get("business"));
  const [options, setOptions] = useState(first);
  const [business, setBusiness] = useState(
    first.find((p) => p.id === preferred)?.id || first[0]?.id || 0,
  );
  const [recent, setRecent] = useState<Summary[]>();
  const [error, setError] = useState("");
  const [offset, setOffset] = useState(0);
  useEffect(() => {
    let active = true;
    if (first.length > 12 || page)
      profiles()
        .then((rows) => {
          if (active) {
            setOptions(rows);
            if (rows.some((p) => p.id === preferred)) setBusiness(preferred);
          }
        })
        .catch((e) => setError(explain(e)));
    return () => {
      active = false;
    };
  }, [page, first, preferred]);
  useEffect(() => {
    let active = true;
    setRecent(undefined);
    setError("");
    if (business)
      posters<Summary[]>(
        "?business_id=" + business + "&limit=5&offset=" + offset,
      )
        .then((data) => {
          if (active) setRecent(data);
        })
        .catch((e) => {
          if (active) setError(explain(e));
        });
    else setRecent([]);
    return () => {
      active = false;
    };
  }, [business, offset]);
  const [overview, setOverview] = useState<{
    total: number;
    success: number;
    failed: number;
    businesses: number;
    gallery: Summary[];
  }>();
  const [all, setAll] = useState(false);
  const [galleryOffset, setGalleryOffset] = useState(0);
  const [galleryError, setGalleryError] = useState("");
  useEffect(() => {
    let active = true;
    posters<typeof overview>("/overview?offset=" + galleryOffset)
      .then((data) => {
        if (active) setOverview(data);
      })
      .catch((e) => {
        if (active) setGalleryError(explain(e));
      });
    return () => {
      active = false;
    };
  }, [galleryOffset]);
  useEffect(() => {
    if (overview && location.hash === "#gallery") {
      setAll(true);
      document.getElementById("gallery")?.scrollIntoView();
    }
  }, [overview]);
  return (
    <div className="studio">
      <div className="row welcome">
        <div>
          <h1>Welcome, {user}</h1>
          <p>Turn your ideas into professional posters.</p>
        </div>
        <Link
          className="primary"
          href={business ? "/posters/new?business=" + business : "/business"}
        >
          <Plus size={18} />
          {business ? "Create Poster" : "Add business"}
        </Link>
      </div>
      {galleryError && <p role="alert">{galleryError}</p>}
      {overview && (
        <>
          <div className="metrics">
            {(
              [
                ["Total generations", overview.total, Images],
                ["Successful", overview.success, CheckCircle],
                ["Failed", overview.failed, CircleAlert],
                ["Businesses", overview.businesses, Building2],
              ] as const
            ).map(([label, value, Icon]) => (
              <div key={label}>
                <span>
                  <Icon size={16} />
                  {label}
                </span>
                <strong>{value}</strong>
              </div>
            ))}
          </div>
          <small>
            Latest generation per saved project, including jobs in progress.
          </small>
          <div className="row heading" id="gallery">
            <h2>{all ? "Poster history" : "Recent posters"}</h2>
            {overview.success > 0 && (
              <button
                onClick={() => {
                  setAll(!all);
                  setGalleryOffset(0);
                }}
              >
                {all ? "Show recent" : "View all"}
              </button>
            )}
          </div>
          {overview.gallery.length ? (
            <div className="gallery">
              {overview.gallery.slice(0, all ? 12 : 4).map((item) => (
                <Thumbnail key={item.id} item={item} />
              ))}
            </div>
          ) : (
            <section className="empty">
              <Images />
              <h3>No finished posters yet</h3>
              <Link href={business ? "/posters/new" : "/business"}>
                Start your first poster
              </Link>
            </section>
          )}
          {all && (
            <div className="tools pager">
              {galleryOffset > 0 && (
                <button onClick={() => setGalleryOffset(galleryOffset - 12)}>
                  Previous
                </button>
              )}
              {galleryOffset + 12 < overview.success && (
                <button onClick={() => setGalleryOffset(galleryOffset + 12)}>
                  Next
                </button>
              )}
            </div>
          )}
        </>
      )}
      <div id="recent-projects" className="row heading">
        <h2>Recent projects</h2>
        {options.length > 0 && (
          <select
            aria-label="Business profile"
            value={business}
            onChange={(e) => {
              setBusiness(Number(e.target.value));
              setOffset(0);
            }}
          >
            {options.map((p) => (
              <option value={p.id} key={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        )}
      </div>
      {error ? (
        <p role="alert">{error}</p>
      ) : !recent ? (
        <p role="status">Loading projects…</p>
      ) : recent.length === 0 ? (
        <section className="blank">
          <FilePenLine size={26} />
          <div>
            <h3>No poster drafts yet</h3>
            <p>Your saved drafts will appear here.</p>
          </div>
        </section>
      ) : (
        <div className="recent">
          {recent.slice(0, 4).map((row) => (
            <Link key={row.id} href={"/posters/" + row.id}>
              <FilePenLine />
              <div>
                <strong>{row.title || "Untitled poster"}</strong>
                <p>
                  {formats[row.poster_format][0]} · {row.width} × {row.height}
                </p>
              </div>
              <small>
                Draft · {new Date(row.updated_at).toLocaleDateString()}
              </small>
              <ArrowUpRight size={16} />
            </Link>
          ))}
        </div>
      )}
      <div className="tools pager">
        {offset > 0 && (
          <button onClick={() => setOffset(offset - 4)}>Newer drafts</button>
        )}
        {recent && recent.length > 4 && (
          <button onClick={() => setOffset(offset + 4)}>Older drafts</button>
        )}
      </div>
    </div>
  );
}
function Thumbnail({ item }: { item: Summary }) {
  const src = apiOrigin + "/api/posters/" + item.id + "/image";
  const title =
    item.title || item.business_name + " · " + formats[item.poster_format][0];
  return (
    <article>
      <Link href={"/posters/" + item.id}>
        <img src={src} alt={title} loading="lazy" />
      </Link>
      <strong>{title}</strong>
      <small>{new Date(item.created_at).toLocaleDateString()}</small>
      <div className="row">
        <Link href={"/posters/" + item.id}>View</Link>
        <DownloadPNG title={title} id={item.id} image={src} />
      </div>
    </article>
  );
}
