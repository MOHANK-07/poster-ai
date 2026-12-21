import DownloadPNG from "./download";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Expand,
  History,
  Plus,
  ImagePlus,
  Sparkles,
} from "lucide-react";
import { apiOrigin } from "../[step]/api";
import { explain } from "../dashboard/api";
import { Draft, Generation, generatePoster, posters } from "./api";

const progress: Record<string, string> = {
  reference: "Checking your selected assets…",
  vision: "Analyzing your reference image…",
  prompt: "Planning the layout and typography…",
  image: "Generating the poster image…",
  render: "Preparing the final PNG…",
  storage: "Saving your poster privately…",
};

export default function PosterImage({
  children,
  draft,
  disabled,
}: {
  children: React.ReactNode;
  draft: Draft;
  disabled: boolean;
}) {
  const [state, setState] = useState<Generation>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const lock = useRef(false);
  const path = "/" + draft.id + "/";
  const image = apiOrigin + "/api/posters" + path + "image";
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const next = await posters<Generation>(path + "image-status");
        if (!active) return;
        setState(next);
        if (next.status === "generating") timer = setTimeout(poll, 2000);
        else if (next.retry_at) {
          const remaining = Date.parse(next.retry_at) - Date.now();
          timer = setTimeout(poll, Math.max(2000, Math.min(60000, remaining)));
        }
      } catch (e) {
        if (active) setError(explain(e));
      }
    }
    void poll();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [path, refresh]);
  async function generate() {
    if (disabled || lock.current || !state) return;
    lock.current = true;
    setBusy(true);
    try {
      setState(await generatePoster(draft, state.revision));
      setRefresh((x) => x + 1);
    } catch (e) {
      setError(explain(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  if (!error && (busy || state?.status === "generating"))
    return (
      <section
        className="generating"
        data-variant={(draft.id + (state?.revision ?? 0)) % 3}
      >
        <div className="wave" aria-hidden="true">
          {Array.from({ length: 10 }, (_, i) => (
            <i
              key={i}
              style={{
                animationDelay: -i * 0.25 + "s",
                rotate: i * 18 + "deg",
              }}
            />
          ))}
          <Sparkles size={36} />
        </div>
        <h2>PosterPilot</h2>
        <p role="status">
          {progress[state?.stage ?? ""] ?? "Creating your poster…"}
        </p>
        <small>You can leave this page and reopen your project.</small>
      </section>
    );
  if (error)
    return (
      <p role="alert">
        {error}{" "}
        <button
          type="button"
          onClick={() => {
            setError("");
            setState(undefined);
            setRefresh((x) => x + 1);
          }}
        >
          Refresh preview
        </button>
      </p>
    );
  if (!state) return <p role="status">Checking artwork…</p>;
  if (state.status === "ready")
    return (
      <div className="finished">
        <div className="row">
          <Link href="/dashboard">
            <ArrowLeft size={17} />
            Dashboard
          </Link>
          <div className="tools">
            <span>Ready</span>
            <time dateTime={draft.created_at}>
              {new Date(draft.created_at).toLocaleDateString(undefined, {
                dateStyle: "medium",
              })}
            </time>
          </div>
        </div>
        <h1 className="sr-only">Completed poster</h1>
        <figure>
          <img
            src={image}
            alt="Generated poster preview"
            width={draft.width}
            height={draft.height}
            onError={() => setError("Couldn’t load the private image.")}
          />
        </figure>
        <div className="result-actions">
          <DownloadPNG id={draft.id} image={image} />
          <a href={image} target="_blank" rel="noreferrer">
            <Expand />
            View Full Size
          </a>
          <Link href={"/posters/new?business=" + draft.business_id}>
            <Plus />
            Create Another Poster
          </Link>
          <Link href="/dashboard#gallery">
            <History />
            Poster History
          </Link>
        </div>
      </div>
    );
  return (
    <>
      <div className="row review-title">
        <div>
          <h1>Poster workspace</h1>
          {draft.title && <p>{draft.title}</p>}
        </div>
      </div>
      <section aria-label="Poster artwork" className="poster-art stack">
        <div className="row">
          <h3>Poster artwork</h3>
          <span>
            {draft.width} × {draft.height} px
          </span>
        </div>
        {state.error && (
          <p role="alert" data-error-code={state.error_code}>
            {state.error}
          </p>
        )}
        {state.retry_at && (
          <p>Try again after {new Date(state.retry_at).toLocaleString()}.</p>
        )}
        {disabled && <p>Save your instructions before generating.</p>}
        {(state.status === "idle" || state.retryable) && (
          <>
            <p>
              Cloudflare receives your saved brief, selected business
              information and any reference image. Your logo is added locally.
            </p>
            <button
              type="button"
              className="solid"
              disabled={disabled}
              onClick={generate}
            >
              <ImagePlus size={18} />
              {state.status === "failed" ? "Retry generation" : "Generate"}
            </button>
          </>
        )}
      </section>
      {children}
    </>
  );
}
