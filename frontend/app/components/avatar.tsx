import { useState, useEffect } from "react";
import { apiOrigin } from "../[step]/api";
import { apiRequest, explain } from "../dashboard/api";

export default function Avatar({
  user,
  editable = false,
}: {
  user: string;
  editable?: boolean;
}) {
  const [version, refresh] = useState(0);
  const [photo, setPhoto] = useState("");
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const update = () => refresh((n) => n + 1);
    window.addEventListener("photo-change", update);
    return () => window.removeEventListener("photo-change", update);
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    let url = "";
    setPhoto("");
    fetch(apiOrigin + "/api/auth/photo", {
      credentials: "include",
      cache: "no-store",
      signal: controller.signal,
    })
      .then(async (response) => {
        if (response.status === 204) return;
        if (!response.ok) throw new Error();
        const blob = await response.blob();
        if (!controller.signal.aborted) {
          url = URL.createObjectURL(blob);
          setPhoto(url);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted && editable)
          setError("Couldn’t load your photo.");
      });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [user, version, editable]);
  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  async function change(remove = false) {
    if (busy || (!remove && !file)) return;
    setBusy(true);
    setError("");
    const body = new FormData();
    if (file) body.append("file", file);
    try {
      await apiRequest(
        "/auth/photo",
        remove ? "DELETE" : "POST",
        remove ? undefined : body,
      );
      setFile(undefined);
      window.dispatchEvent(new Event("photo-change"));
    } catch (e) {
      setError(explain(e));
    } finally {
      setBusy(false);
    }
  }
  const avatar = (
    <span className="account-avatar">
      {preview || photo ? (
        <img
          alt={preview ? "Photo preview" : "Profile photo"}
          src={preview || photo}
        />
      ) : (
        user.slice(0, 2).toUpperCase()
      )}
    </span>
  );
  if (!editable) return avatar;
  return (
    <div className="tools photo-tools">
      {avatar}
      {file ? (
        <>
          <button className="solid" disabled={busy} onClick={() => change()}>
            Confirm upload
          </button>
          <button
            disabled={busy}
            onClick={() => {
              setFile(undefined);
              setError("");
            }}
          >
            Cancel
          </button>
        </>
      ) : (
        <>
          <label className="file-action">
            {photo ? "Replace photo" : "Upload photo"}
            <input
              type="file"
              disabled={busy}
              accept="image/png,image/jpeg,image/webp"
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (!f) return;
                if (
                  !["image/png", "image/jpeg", "image/webp"].includes(f.type) ||
                  f.size > 5242880
                )
                  return setError("Choose a JPEG, PNG or WebP up to 5 MB.");
                setError("");
                setFile(f);
              }}
            />
          </label>
          {photo && (
            <button disabled={busy} onClick={() => change(true)}>
              Remove photo
            </button>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
