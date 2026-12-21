import PosterImage from "./poster-image";
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Save, Trash2 } from "lucide-react";
import { explain, imageUrl } from "../dashboard/api";
import { Draft, formats, labels, posters } from "./api";

export default function Review({ item }: { item: Draft }) {
  const [draft, setDraft] = useState(item);
  const [saved, setSaved] = useState(item);
  const briefChanged =
    draft.user_instructions !== saved.user_instructions ||
    draft.voice_transcription !== saved.voice_transcription;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const locked = useRef(false);
  const router = useRouter();
  async function save(remove = false) {
    if (locked.current) return;
    if (
      remove &&
      !window.confirm(
        "Delete this draft? Your business and saved brand assets will remain.",
      )
    )
      return;
    if (
      !remove &&
      !(draft.user_instructions.trim() || draft.voice_transcription.trim())
    ) {
      setError("Keep instructions or a voice transcript.");
      return;
    }
    if (
      !remove &&
      briefChanged &&
      !window.confirm(
        "Changing the brief removes any generated poster. Continue?",
      )
    )
      return;
    setBusy(true);
    locked.current = true;
    setError("");
    setNotice("");
    try {
      const { title, content, user_instructions, voice_transcription } = draft;
      if (remove) {
        await posters("/" + draft.id, "DELETE", undefined, draft.updated_at);
        router.replace("/dashboard?business=" + draft.business_id);
        return;
      }
      const result = await posters<Draft>(
        "/" + draft.id,
        "PATCH",
        {
          title: title?.trim() || null,
          content,
          user_instructions,
          voice_transcription,
        },
        draft.updated_at,
      );
      setDraft(result);
      setSaved(result);
      setNotice("Draft saved.");
    } catch (e) {
      setError(explain(e));
    } finally {
      setBusy(false);
      locked.current = false;
    }
  }
  function update(patch: Partial<Draft>) {
    setDraft({ ...draft, ...patch });
    setNotice("");
    setError("");
  }
  return (
    <PosterImage
      key={JSON.stringify([saved.user_instructions, saved.voice_transcription])}
      draft={saved}
      disabled={busy || briefChanged}
    >
      <div className="review-grid">
        <section className="stack">
          <h2>Manual poster content</h2>
          <p>
            Manual copy is saved separately. Generation uses your instructions
            and voice transcript.
          </p>
          {(Object.keys(labels) as (keyof typeof labels)[]).map((key) => (
            <label key={key}>
              {labels[key]}
              <textarea
                aria-label={labels[key]}
                disabled={busy}
                rows={
                  ["supporting_description", "contact_details"].includes(key)
                    ? 3
                    : 1
                }
                maxLength={
                  key === "brand_name"
                    ? 140
                    : key === "contact_details"
                      ? 32000
                      : 4000
                }
                value={draft.content[key]}
                onChange={(e) =>
                  update({
                    content: { ...draft.content, [key]: e.target.value },
                  })
                }
              />
            </label>
          ))}
        </section>
        <section className="stack">
          <h2>Project summary</h2>
          <label>
            Project title
            <input
              disabled={busy}
              maxLength={140}
              value={draft.title || ""}
              onChange={(e) => update({ title: e.target.value })}
            />
          </label>
          <div>
            <h3>{draft.business_name}</h3>
            {draft.branch_name && (
              <p>
                {draft.branch_name}
                {!draft.branch_id && " (removed)"}
              </p>
            )}
            <p>
              {formats[draft.poster_format][0]} · {draft.width} × {draft.height}{" "}
              px
            </p>
            <p>Business logo {draft.include_logo ? "selected" : "excluded"}</p>
          </div>
          <div>
            <h3>Selected contacts</h3>
            {draft.selected_contacts.length ? (
              draft.selected_contacts.map((c, i) => (
                <p key={i}>
                  {c.label} · {c.value}
                </p>
              ))
            ) : (
              <p>None selected</p>
            )}
          </div>
          {draft.reference_asset_id && (
            <div>
              <h3>Reference</h3>
              <img
                className="thumb"
                src={imageUrl(draft.business_id, draft.reference_asset_id)}
                alt="Saved reference"
              />
            </div>
          )}
          <label>
            Instructions
            <textarea
              disabled={busy}
              rows={3}
              maxLength={4000}
              value={draft.user_instructions}
              onChange={(e) => update({ user_instructions: e.target.value })}
            />
          </label>
          <label>
            Voice transcript
            <textarea
              disabled={busy}
              rows={2}
              maxLength={4000}
              value={draft.voice_transcription}
              onChange={(e) => update({ voice_transcription: e.target.value })}
            />
          </label>
        </section>
      </div>
      <div className="row save-bar">
        <button className="danger" disabled={busy} onClick={() => save(true)}>
          <Trash2 />
          Delete draft
        </button>
        {notice && <span role="status">{notice}</span>}
        {error && <span role="alert">{error}</span>}
        <button className="solid" disabled={busy} onClick={() => save()}>
          <Save />
          {busy ? "Saving…" : "Save draft"}
        </button>
      </div>
    </PosterImage>
  );
}
