import { Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { useVisit } from "../components/visit";

// The stateless endpoint sends a single PNG, without per-node progress.
export default function Creating() {
  const { generation, file, width, height } = useVisit();
  const [now, setNow] = useState(() => Date.now());
  const started = generation?.started;
  useEffect(() => {
    if (!started) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [started]);
  if (!generation) return null;
  const elapsed = Math.max(0, Math.floor((now - generation.started) / 1000));
  const message =
    generation.phase === "prepare"
      ? file
        ? "Preparing your brief and reference image…"
        : "Preparing your brief…"
      : generation.phase === "receive"
        ? "Preparing your PNG preview…"
        : elapsed >= 45
          ? "Still waiting for your poster. Keep this tab open."
          : file
            ? "Creating a design with your reference image…"
            : "Creating a design from your brief…";
  return (
    <section className="generating" aria-labelledby="generation-title">
      <div className="wave" aria-hidden="true">
        {Array.from({ length: 10 }, (_, i) => (
          <i
            key={i}
            style={{ animationDelay: -i * 0.25 + "s", rotate: i * 18 + "deg" }}
          />
        ))}
        <span
          className="poster-outline"
          style={{ aspectRatio: Math.max(0.65, Math.min(1.6, width / height)) }}
        >
          <Sparkles size={30} />
        </span>
      </div>
      <span className="pilot">PosterPilot</span>
      <h1 id="generation-title">Creating your poster</h1>
      <p role="status">{message}</p>
      <div className="generation-meter" aria-hidden="true">
        <span />
      </div>
      <small className="generation-time">
        {width} × {height} px · {Math.floor(elapsed / 60)}:
        {String(elapsed % 60).padStart(2, "0")} elapsed
      </small>
      <button type="button" onClick={() => generation.controller.abort()}>
        Stop waiting
      </button>
    </section>
  );
}
