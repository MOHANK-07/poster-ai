"use client";
import { useEffect, useLayoutEffect, useState, useRef } from "react";
import Link from "next/link";
import { ArrowUp, Plus, X, Sparkles, Download } from "lucide-react";
import { useVisit, checkImage } from "../components/visit";
import Creating from "./creating";
import Voice from "./voice";
import Ratio, { presets } from "./ratio";

function encode(file?: File) {
  if (!file) return undefined;
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Unable to read the image."));
    reader.readAsDataURL(file);
  });
}
export default function Wizard() {
  const {
    businesses,
    selected,
    select,
    instructions,
    setInstructions,
    preset,
    setPreset,
    width,
    setWidth,
    height,
    setHeight,
    file,
    setFile,
    error,
    setError,
    lock,
    generation,
    setGeneration,
    url,
    setUrl,
  } = useVisit();
  const upload = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState("");

  const format = presets[preset].format;
  const prompt = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = prompt.current;
    if (!el) return;
    function resize() {
      if (!el) return;
      el.style.height = "auto";
      el.style.height = el.scrollHeight + "px";
    }
    resize();
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, [instructions, generation, url]);
  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  async function next() {
    if (lock.current) return;
    if (instructions.length > 4000) {
      setError("Shorten your idea to 4,000 characters or fewer.");
      return;
    }
    if (!instructions.trim()) {
      setError("Type or dictate your poster idea.");
      return;
    }
    if (
      !Number.isInteger(width) ||
      !Number.isInteger(height) ||
      width < 128 ||
      height < 128 ||
      width > 6000 ||
      height > 6000 ||
      width * height > 16000000
    ) {
      setError(
        "Use whole numbers from 128 to 6,000 pixels per side, up to 16 megapixels.",
      );
      return;
    }
    const controller = new AbortController();
    const pending = { controller, started: Date.now() };
    const signal = AbortSignal.any([
      controller.signal,
      AbortSignal.timeout(360000),
    ]);
    setGeneration({ ...pending, phase: "prepare" });
    lock.current = true;
    setError("");

    try {
      const company = businesses[selected];
      const business = company
        ? { ...company, logo: await encode(company.logo) }
        : undefined;
      const base = (
        process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
      ).replace(/\/$/, "");
      const reference = await encode(file);
      signal.throwIfAborted();
      setGeneration({ ...pending, phase: "request" });
      const response = await fetch(base + "/api/generate", {
        method: "POST",
        cache: "no-store",
        credentials: "omit",
        signal,
        headers: { "Content-Type": "application/json", "X-PosterAI": "1" },
        body: JSON.stringify({
          instructions,
          format,
          width,
          height,
          business,
          reference,
        }),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => null);
        setError(
          data?.error?.message || "Generation failed. Please try again later.",
        );
        return;
      }
      setGeneration({ ...pending, phase: "receive" });
      const png = await response.blob();
      if (!png.size || png.type !== "image/png") {
        setError("No PNG returned. Please try again later.");
        return;
      }
      const src = URL.createObjectURL(png);
      try {
        const image = new Image();
        image.src = src;
        await image.decode();
        signal.throwIfAborted();
        setUrl(src);
      } catch {
        URL.revokeObjectURL(src);
        signal.throwIfAborted();
        setError("The returned PNG could not be opened. Please try again.");
      }
    } catch {
      setError(
        controller.signal.aborted
          ? "Stopped waiting. The server may still finish this request."
          : signal.aborted
            ? "Generation timed out. Please try again later."
            : "Could not complete generation. Check your connection and try again later.",
      );
    } finally {
      lock.current = false;
      setGeneration(undefined);
    }
  }
  if (generation) return <Creating />;
  if (url)
    return (
      <div className="desk stack poster-ready">
        <h1>Your poster is ready</h1>
        <img
          style={{
            maxHeight: "60dvh",
            maxWidth: "100%",
            margin: "auto",
            objectFit: "contain",
          }}
          width={width}
          height={height}
          alt="Generated poster"
          src={url}
        />
        <p>
          Download before refreshing, closing the tab or starting another
          poster.
        </p>
        <div className="tools" style={{ justifyContent: "center" }}>
          <a download="poster.png" href={url}>
            <Download size={18} />
            Download PNG
          </a>
          <button onClick={() => setUrl("")}>Back to brief</button>
        </div>
      </div>
    );
  return (
    <div className="creator">
      <div className="demos" aria-hidden="true">
        {["ORBIT", "Bloom", "FORMA", "Sol"].map((title) => (
          <div key={title}>
            <strong>{title}</strong>
            <small>DEMO ARTWORK</small>
          </div>
        ))}
      </div>
      <div className="desk">
        <div className="pilot">
          <Sparkles size={16} />
          PosterPilot
        </div>
        <h1>What poster should we create?</h1>
        <p>
          Describe your idea. PosterPilot will turn it into a professional
          poster.
        </p>
        <fieldset>
          <div className="composer">
            {preview && (
              <div className="attachment">
                <img alt="Reference preview" src={preview} />
                <button onClick={() => upload.current?.click()}>Replace</button>
                <button
                  aria-label="Remove reference"
                  onClick={() => {
                    setFile(undefined);
                  }}
                >
                  <X />
                </button>
              </div>
            )}
            <textarea
              ref={prompt}
              aria-label="Poster idea"
              maxLength={4000}
              rows={4}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              placeholder="Describe your poster idea... Include headlines, offers, products, audience, colours, design preferences or any other instructions."
            />
            <div className="bar">
              <input
                type="file"
                hidden
                ref={upload}
                aria-label="Reference image"
                accept="image/png,image/jpeg,image/webp"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = "";
                  if (!f) return;
                  if (!checkImage(f)) {
                    setError("Select a PNG, JPEG or WebP up to 5 MB.");
                    return;
                  }
                  setError("");

                  setFile(f);
                }}
              />
              <button
                aria-label="Add reference image"
                title="Add reference image"
                onClick={() => upload.current?.click()}
              >
                <Plus />
              </button>
              <Voice
                append={(text) =>
                  setInstructions((old) =>
                    [old, text].filter(Boolean).join(" "),
                  )
                }
              />
              <Ratio
                selected={preset}
                choose={(i) => {
                  if (i === preset) return;
                  setPreset(i);
                  setWidth(presets[i].width);
                  setHeight(presets[i].height);
                }}
              />
              <button className="solid" onClick={() => next()}>
                Generate
                <ArrowUp />
              </button>
            </div>
          </div>
          {presets[preset].label === "Custom" && (
            <div className="pair">
              <label>
                Width (px)
                <input
                  type="number"
                  min={128}
                  max={6000}
                  value={width || ""}
                  onChange={(e) => setWidth(Number(e.target.value))}
                />
              </label>
              <label>
                Height (px)
                <input
                  type="number"
                  min={128}
                  max={6000}
                  value={height || ""}
                  onChange={(e) => setHeight(Number(e.target.value))}
                />
              </label>
            </div>
          )}
          {error && <p role="alert">{error}</p>}
          <div className="row">
            <label>
              Business (optional)
              <select
                value={selected}
                onChange={(e) => select(Number(e.target.value))}
              >
                <option value={-1}>No business</option>
                {businesses.map((b, i) => (
                  <option value={i} key={i}>
                    {b.name}
                  </option>
                ))}
              </select>
            </label>
            <Link href="/business">
              {businesses.length ? "Manage businesses" : "Add a business"} →
            </Link>
          </div>
          <small>
            Only your brief, selected details and optional reference go to AI
            providers. Logos are applied by PosterAI. Download your PNG before
            refreshing or closing this tab. Nothing is saved by PosterAI.
          </small>
        </fieldset>
      </div>
    </div>
  );
}
