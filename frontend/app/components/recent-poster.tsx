"use client";

import Link from "next/link";
import { Download, TriangleAlert } from "lucide-react";
import { useVisit } from "./visit";
import styles from "./recent-poster.module.css";

export default function RecentPoster({
  dashboard = false,
}: {
  dashboard?: boolean;
}) {
  const { recent, setShowPreview } = useVisit();
  if (!recent)
    return dashboard ? (
      <>
        <p>
          Your dashboard is empty. Create and download posters from the
          Workspace. Posters are not saved after your session.
        </p>
        <Link href="/">Open Workspace →</Link>
      </>
    ) : null;
  return (
    <div className={styles.result}>
      {dashboard && <h2>Recent Poster</h2>}
      <img
        className={styles.preview}
        src={recent.url}
        width={recent.width}
        height={recent.height}
        alt="Generated poster"
      />
      <div className={styles.notice}>
        <TriangleAlert size={20} aria-hidden="true" />
        <div>
          {!dashboard && <strong>Your poster is temporary</strong>}
          {dashboard
            ? "Download before refreshing or closing this tab."
            : "Refreshing or closing this tab clears your poster. Download the PNG now to keep a copy."}
        </div>
      </div>
      <div className={styles.actions}>
        <a className="primary" download="poster.png" href={recent.url}>
          <Download size={18} aria-hidden="true" />
          Download PNG
        </a>
        {!dashboard && (
          <button type="button" onClick={() => setShowPreview(false)}>
            Back to brief
          </button>
        )}
      </div>
    </div>
  );
}
