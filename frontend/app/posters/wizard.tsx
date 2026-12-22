import { useEffect, useLayoutEffect, useState, useRef } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowUp, Plus, X, Sparkles } from "lucide-react";
import { ApiError } from "../[step]/api";
import { Creating, message } from "./poster-image";

import { posters, Draft, generatePoster } from "./api";
import Voice from "./voice";

import Ratio, { presets } from "./ratio";
export default function Wizard({ business }: { business: number }) {
  const router = useRouter();
  const [include, setInclude] = useState(false);
  const [preset, setPreset] = useState(1);
  const upload = useRef<HTMLInputElement>(null);

  const [instructions, setInstructions] = useState("");

  const [file, setFile] = useState<File>();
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
  }, [instructions]);
  const [width, setWidth] = useState(1080);
  const [height, setHeight] = useState(1350);
  const [error, setError] = useState("");
  const [created, setCreated] = useState<number>();
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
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
    setBusy(true);
    lock.current = true;
    setError("");
    const payload = {
      business_id: business,
      user_instructions: instructions,
      poster_format: format,
      width,
      height,
      include_company_info: include,
    };
    try {
      let body: object = payload;
      if (file) {
        const form = new FormData();
        form.append("payload", JSON.stringify(payload));
        form.append("file", file);
        body = form;
      }
      const result = await posters<Draft>(
        file ? "/with-reference" : "",
        "POST",
        body,
      );
      setCreated(result.id);
      await generatePoster(result, 0);
      router.replace("/posters/" + result.id);
    } catch (e) {
      setError(
        e instanceof ApiError
          ? message(e.code)
          : "Check your connection and try again.",
      );
      lock.current = false;
      setBusy(false);
    }
  }
  if (busy) return <Creating />;
  if (created)
    return (
      <section className="poster-message">
        <h1>We couldn’t confirm your poster’s status</h1>
        <p role="alert">{error}</p>
        <Link href={"/posters/" + created}>Check poster status</Link>
      </section>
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
                  if (
                    !["image/jpeg", "image/png", "image/webp"].includes(
                      f.type,
                    ) ||
                    f.size > 5242880
                  ) {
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
          <label className="company-opt">
            <input
              type="checkbox"
              checked={include}
              onChange={(e) => setInclude(e.target.checked)}
            />
            <span>
              Include company information
              <small>
                Include your company's saved details and logo in this poster.
              </small>
            </span>
          </label>
        </fieldset>
      </div>
    </div>
  );
}
