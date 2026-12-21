import { useEffect, useLayoutEffect, useState, useRef } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowUp,
  Plus,
  X,
  Sparkles,
  Building2,
  Images,
  ChevronDown,
} from "lucide-react";
import { Profile, Detail, details, explain, imageUrl } from "../dashboard/api";
import { address, Logo } from "../dashboard/profile";
import { posters, Draft, generatePoster } from "./api";
import Voice from "./voice";

import Ratio, { presets } from "./ratio";
export default function Wizard({
  options,
  initial,
}: {
  options: Profile[];
  initial: number;
}) {
  const router = useRouter();
  const [business, setBusiness] = useState(
    options.find((p) => p.id === initial)?.id || options[0].id,
  );
  const [data, setData] = useState<Detail>();
  const [branch, setBranch] = useState(0);
  const [preset, setPreset] = useState(1);
  const upload = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");

  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState("");
  const [ref, setRef] = useState(0);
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
  const [chosen, setChosen] = useState<string[]>(["name"]);
  const [logo, setLogo] = useState(false);
  const [error, setError] = useState("");
  const [created, setCreated] = useState<number>();
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  useEffect(() => {
    let active = true;
    setError("");
    details(business)
      .then((value) => {
        if (active) setData(value);
      })
      .catch((e) => {
        if (active) setError(explain(e));
      });
    return () => {
      active = false;
    };
  }, [business]);
  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  const b = data?.business;
  const location = data?.branches.find((x) => x.id === branch);
  const references = data?.assets.filter((a) => a.kind === "reference") || [];
  const contacts = (data?.contacts || []).filter(
    (c) => !c.branch_id || c.branch_id === branch,
  );
  const image = preview || (ref ? imageUrl(business, ref) : "");
  function resetContacts() {
    setChosen(["name"]);
    setLogo(false);
  }
  function choice(key: string, label: string, value: string) {
    return (
      <label className="pick" key={key}>
        <input
          type="checkbox"
          checked={chosen.includes(key)}
          onChange={(e) =>
            setChosen(
              e.target.checked
                ? [...chosen, key]
                : chosen.filter((v) => v !== key),
            )
          }
        />
        <span>
          {label}
          <strong>{value}</strong>
        </span>
      </label>
    );
  }
  async function next(generate = false) {
    if (!data || lock.current) return;
    if (instructions.length > 4000) {
      setError("Shorten your idea to 4,000 characters or fewer.");
      return;
    }
    if (!instructions.trim()) {
      setError("Enter instructions or add a voice transcript.");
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
      branch_id: branch || null,
      title: title.trim() || null,
      user_instructions: instructions,
      include_business_name: chosen.includes("name"),
      include_branch_name: chosen.includes("branchName"),
      include_description: chosen.includes("description"),
      include_address: chosen.includes("address"),
      poster_format: format,
      width,
      height,
      include_logo: logo,
      selected_contact_ids: contacts
        .filter((c) => chosen.includes(String(c.id)))
        .map((c) => c.id),
      include_business_email: chosen.includes("office"),
      include_branch_email: chosen.includes("branch"),
      include_website: chosen.includes("web"),
      reference_asset_id: ref || null,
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
      if (generate) await generatePoster(result, 0);
      router.replace("/posters/" + result.id);
    } catch (e) {
      setError(explain(e));
      lock.current = false;
      setBusy(false);
    }
  }
  if (created) {
    return (
      <section className="stack">
        {error ? (
          <>
            <p role="alert">Draft saved. {error}</p>
            <Link href={"/posters/" + created}>Open saved poster</Link>
          </>
        ) : (
          <p role="status">Opening your poster…</p>
        )}
      </section>
    );
  }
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
        <fieldset disabled={busy}>
          <div className="composer">
            {image && (
              <div className="attachment">
                <img alt="Reference preview" src={image} />
                <button onClick={() => upload.current?.click()}>Replace</button>
                <button
                  aria-label="Remove reference"
                  onClick={() => {
                    setFile(undefined);
                    setRef(0);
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
                  setRef(0);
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
              <button
                className="solid"
                disabled={!data || busy}
                onClick={() => next(true)}
              >
                {busy ? "Saving…" : "Generate"}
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
          <div className="pair">
            <label>
              Business profile
              <span className="business-select">
                <select
                  value={business}
                  onChange={(e) => {
                    if (Number(e.target.value) === business) return;
                    setBusiness(Number(e.target.value));
                    setData(undefined);
                    setBranch(0);
                    resetContacts();
                    setRef(0);
                    setFile(undefined);
                  }}
                >
                  {options.map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.name}
                    </option>
                  ))}
                </select>
                <ChevronDown size={16} />
              </span>
            </label>
            <label>
              Project title (optional)
              <input
                value={title}
                maxLength={140}
                placeholder="Untitled poster"
                onChange={(e) => setTitle(e.target.value)}
              />
            </label>
          </div>
          {references.length > 0 && (
            <details className="saved">
              <summary>
                <Images size={17} />
                Use a saved reference
                <ChevronDown size={16} />
              </summary>
              <div className="tools">
                {references.map((x, i) => (
                  <button
                    key={x.id}
                    aria-label={"Saved reference " + (i + 1)}
                    aria-pressed={ref === x.id}
                    onClick={() => {
                      setFile(undefined);
                      setRef(x.id);
                    }}
                  >
                    <img
                      className="thumb"
                      alt="Saved reference"
                      src={imageUrl(business, x.id)}
                    />
                  </button>
                ))}
              </div>
            </details>
          )}
          {b && data && (
            <details className="include">
              <summary>
                <Building2 size={17} />
                Include business information
                <ChevronDown size={16} />
              </summary>
              {data.branches.length > 0 && (
                <label>
                  Branch
                  <select
                    value={branch}
                    onChange={(e) => {
                      setBranch(Number(e.target.value));
                      resetContacts();
                    }}
                  >
                    <option value={0}>All business contacts</option>
                    {data.branches.map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <div className="choices">
                {choice("name", "Company name", b.name)}
                {b.description ? (
                  choice("description", "Business description", b.description)
                ) : (
                  <small>No description saved.</small>
                )}
                {address(b) ? (
                  choice("address", "Business address", address(b))
                ) : (
                  <small>No address saved.</small>
                )}
                {location && choice("branchName", "Branch name", location.name)}
                {contacts.map((c) =>
                  choice(String(c.id), c.label || c.type, c.value),
                )}
                {!contacts.some((x) => x.type === "phone") && (
                  <small>No phone saved.</small>
                )}
                {b.email && choice("office", "Contact email", b.email)}
                {location?.email &&
                  choice("branch", "Branch email", location.email)}
                {!b.email &&
                  !location?.email &&
                  !contacts.some((x) => x.type === "email") && (
                    <small>No email saved.</small>
                  )}
                {b.website && choice("web", "Website", b.website)}
                {b.logo_id ? (
                  <label className="pick">
                    <input
                      type="checkbox"
                      checked={logo}
                      onChange={(e) => setLogo(e.target.checked)}
                    />
                    <Logo b={b} />
                    Company logo
                  </label>
                ) : (
                  <small>No logo uploaded.</small>
                )}
              </div>
              <Link href={"/dashboard/" + business}>Manage business</Link>
            </details>
          )}
          <div className="row">
            <small>
              Cloudflare receives your brief, selected details and reference.
              Logos are added locally.
            </small>
            <button disabled={!data || busy} onClick={() => next()}>
              Create draft
            </button>
          </div>
        </fieldset>
      </div>
    </div>
  );
}
