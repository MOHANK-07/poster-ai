import DownloadPNG from "./download";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Plus, Images, ImageOff, Hourglass } from "lucide-react";
import { apiOrigin } from "../[step]/api";
import { explain } from "../dashboard/api";
import { formats, posters, Summary } from "./api";

const labels = {
  ready: "Ready",
  failed: "Failed",
  generating: "Generating",
  queued: "Queued",
  pending: "Queued",
  running: "Generating",
  approved: "Approved",
  review: "Review",
};
type Item = Summary & { outcome: keyof typeof labels; description: string };
export default function Studio() {
  const [overview, setOverview] = useState<{
    total: number;
    success: number;
    failed: number;
    businesses: number;
    gallery: Item[];
  }>();
  const [all, setAll] = useState(false);
  const [galleryOffset, setGalleryOffset] = useState(0);
  const [galleryError, setGalleryError] = useState("");
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    function refresh() {
      posters<NonNullable<typeof overview>>("/overview?offset=" + galleryOffset)
        .then((data) => {
          if (active) {
            setOverview(data);
            setGalleryError("");
            if (
              data.gallery.some((x) =>
                ["generating", "queued", "running", "pending"].includes(
                  x.outcome,
                ),
              )
            )
              timer = setTimeout(refresh, 5000);
          }
        })
        .catch((e) => {
          if (active) setGalleryError(explain(e));
        });
    }
    refresh();
    return () => {
      clearTimeout(timer);
      active = false;
    };
  }, [galleryOffset]);
  useEffect(() => {
    if (overview && !all && location.hash === "#gallery") {
      setAll(true);
      document.getElementById("gallery")?.scrollIntoView();
    }
  }, [!!overview]);
  return (
    <div className="studio">
      <div className="row welcome">
        <div>
          <h1>Welcome back</h1>
          <p>Your creative workspace, all in one place.</p>
        </div>
        <Link className="primary" href={"/posters/new"}>
          <Plus size={18} />
          Create Poster
        </Link>
      </div>
      {galleryError && <p role="alert">{galleryError}</p>}
      {overview && (
        <>
          <div className="metrics">
            {(
              [
                ["Total generations", overview.total],
                ["Successful", overview.success],
                ["Failed", overview.failed],
                ["Businesses", overview.businesses],
              ] as const
            ).map(([label, value]) => (
              <div key={label}>
                <span>{label}</span>
                <strong>{value}</strong>
              </div>
            ))}
          </div>
          <div className="row heading" id="gallery">
            <h2>{all ? "Poster history" : "Recent Posters"}</h2>
            {overview.total > 4 && (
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
              <h3>No posters yet</h3>
              <Link href={overview.businesses ? "/posters/new" : "/business"}>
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
              {galleryOffset + 12 < overview.total && (
                <button onClick={() => setGalleryOffset(galleryOffset + 12)}>
                  Next
                </button>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
function Thumbnail({ item }: { item: Item }) {
  const src = apiOrigin + "/api/posters/" + item.id + "/image";
  const description =
    item.title?.trim() ||
    item.description?.trim() ||
    formats[item.poster_format][0];
  const words = description.replace(/\s+/g, " ");
  const short = Array.from(words).slice(0, 60).join("");
  const title =
    short === words ? words : (short.replace(/\s+\S*$/, "") || short) + "…";
  const status = labels[item.outcome];
  return (
    <article data-status={status}>
      <Link href={"/posters/" + item.id} aria-label={"View " + title}>
        {item.outcome === "ready" ? (
          <img src={src} alt={title} loading="lazy" />
        ) : item.outcome === "failed" ? (
          <ImageOff aria-hidden />
        ) : (
          <Hourglass aria-hidden />
        )}
      </Link>
      <div className="row details">
        <time dateTime={item.created_at}>
          {new Date(item.created_at).toLocaleDateString(undefined, {
            dateStyle: "medium",
          })}
        </time>
        <span>{status}</span>
      </div>
      <strong>{title}</strong>
      <div className="row gallery-actions">
        <Link href={"/posters/" + item.id}>View</Link>
        {item.outcome === "ready" && (
          <DownloadPNG title={title} id={item.id} image={src} />
        )}
      </div>
    </article>
  );
}
