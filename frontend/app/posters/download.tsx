import { Download } from "lucide-react";
import { useState } from "react";

export default function DownloadPNG({
  id,
  image,
  title,
}: {
  id: number;
  image: string;
  title?: string;
}) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  async function save() {
    if (pending) return;
    setPending(true);
    setError("");
    try {
      const response = await fetch(image + "?download=true", {
        credentials: "include",
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(60000),
      });
      if (response.status === 401) {
        setError("Sign in again to download your poster.");
        return;
      }
      if (
        !response.ok ||
        response.headers.get("content-type")?.split(";")[0] !== "image/png"
      )
        throw new Error();
      const blob = await response.blob();
      const signature = new Uint8Array(await blob.slice(0, 8).arrayBuffer());
      if (
        ![137, 80, 78, 71, 13, 10, 26, 10].every(
          (byte, i) => signature[i] === byte,
        )
      )
        throw new Error();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "poster-" + id + ".png";
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch {
      setError("Couldn’t download the PNG. Please try again.");
    } finally {
      setPending(false);
    }
  }
  return (
    <>
      <button
        type="button"
        className={title ? "" : "solid"}
        aria-label={title ? "Download " + title : undefined}
        disabled={pending}
        onClick={save}
      >
        <Download size={17} />
        {pending ? "Downloading…" : title ? "Download" : "Download PNG"}
      </button>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
