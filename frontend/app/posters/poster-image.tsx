import DownloadPNG from "./download";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Expand,
  History,
  Plus,
  RotateCcw,
  Copy,
  Sparkles,
} from "lucide-react";
import { apiOrigin, ApiError } from "../[step]/api";
import { Draft, Generation, generatePoster, posters } from "./api";

const progress: Record<string, string> = {
  reference: "Checking your images…",
  vision: "Studying your reference…",
  prompt: "Preparing the visual concept…",
  image: "Designing your poster…",
  render: "Adding the finishing touches…",
  storage: "Saving your poster…",
};
export function Creating({
  stage,
  variant = 0,
}: {
  stage?: string | null;
  variant?: number;
}) {
  return (
    <section className="generating" data-variant={variant}>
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

      <span className="pilot">PosterPilot</span>
      <h1>Creating your poster</h1>
      <p role="status">
        {progress[stage ?? ""] ?? "Getting everything ready…"}
      </p>
    </section>
  );
}
export function message(code?: string | null) {
  if (code?.endsWith("quota"))
    return "You’ve reached the generation limit. Try again after it resets.";
  switch (code) {
    case "rate":
    case "limited":
      return "PosterAI is busy right now. Wait a moment before trying again.";
    case "deadline":
    case "timeout":
      return "This took longer than expected. Please try again.";
    case "network":
      return "The connection was interrupted. Please check your connection.";
    case "interrupted":
      return "Generation stopped before your poster was finished.";
    case "reference":
    case "vision_request":
    case "invalid_image":
    case "too_large":
      return "Choose a different reference image in PNG, JPEG or WebP format, up to 5 MB.";
    case "logo":
      return "Check your company logo in Business before trying again.";
    case "refusal":
      return "We couldn’t use this idea or reference. Please try a different one.";
    case "configuration":
    case "credentials":
    case "plan":
    case "unavailable":
    case "model":
    case "parameter":
    case "schema":
      return "Poster creation is unavailable. Please contact your administrator.";
    case "invalid_session":
      return "Sign in again to continue.";
    case "default_business":
      return "Check your default company in Business and refresh the workspace.";
    case "storage":
    case "database":
      return "We couldn’t save your poster. Please try again later.";
    case "render":
    case "invalid":
    case "validation":
    case "response":
    case "style_validation":
      return "We couldn’t finish the artwork. Try again or simplify your idea.";
    default:
      return "We couldn’t complete your poster. Please try again later.";
  }
}
export default function PosterImage({ draft }: { draft: Draft }) {
  const [copy, setCopy] = useState("");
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
      } catch {
        if (active)
          setError("We couldn’t check your poster’s status. Please refresh.");
      }
    }
    void poll();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [path, refresh]);
  async function generate() {
    if (lock.current || !state || (state.status !== "idle" && !state.retryable))
      return;
    lock.current = true;
    setBusy(true);
    try {
      setState(await generatePoster(draft, state.revision));
      setRefresh((x) => x + 1);
    } catch (e) {
      setError(
        e instanceof ApiError
          ? message(e.code)
          : "Check your connection and refresh to see your poster’s status.",
      );
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  if (!error && (busy || state?.status === "generating"))
    return (
      <Creating
        stage={busy ? null : state?.stage}
        variant={(draft.id + (state?.revision ?? 0)) % 3}
      />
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
          Refresh status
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
            onError={() => setError("Couldn’t load your poster.")}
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

  const failed = state.status === "failed";
  const original = [draft.user_instructions, draft.voice_transcription]
    .filter(Boolean)
    .join("\n");
  return (
    <div className="poster-message">
      <span className="pilot">
        <Sparkles size={17} />
        PosterPilot
      </span>
      <h1>
        {failed
          ? "Your poster couldn’t be created"
          : "Ready to create your poster?"}
      </h1>
      {failed && <p role="alert">{message(state.error_code)}</p>}
      {state.retry_at && (
        <p>Try again after {new Date(state.retry_at).toLocaleString()}.</p>
      )}
      <div className="tools">
        {(!failed || state.retryable) && (
          <button type="button" className="solid" onClick={generate}>
            <RotateCcw />
            {failed ? "Retry generation" : "Generate"}
          </button>
        )}
        {original && (
          <button
            type="button"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(original);
                setCopy("Idea copied");
              } catch {
                setCopy("Allow clipboard access to copy your idea.");
              }
            }}
          >
            <Copy />
            Copy idea
          </button>
        )}
        <Link href="/dashboard">Dashboard</Link>
      </div>
      {copy && <small role="status">{copy}</small>}
    </div>
  );
}
