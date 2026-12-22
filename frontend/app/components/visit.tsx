"use client";
import {
  createContext,
  useContext,
  useState,
  useRef,
  useEffect,
  type ReactNode,
} from "react";

export type Business = {
  name: string;
  logo?: File;
  [key: string]: string | File | undefined;
};
export const accept = "image/png,image/jpeg,image/webp";
export function checkImage(file: File) {
  return (
    accept.split(",").includes(file.type) &&
    file.size > 0 &&
    file.size <= 5242880
  );
}
function useStateForVisit() {
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [selected, select] = useState(-1);
  const [instructions, setInstructions] = useState("");
  const [file, setFile] = useState<File>();
  const [preset, setPreset] = useState(1);
  const [width, setWidth] = useState(1080);
  const [height, setHeight] = useState(1350);
  // Retain a single pending request across in-app navigation.
  const [generation, setGeneration] = useState<{
    phase: "prepare" | "request" | "receive";
    started: number;
  }>();
  const lock = useRef(false);
  const [error, setError] = useState("");
  // Editing the brief only hides the preview. Keep one decoded result per tab.
  const [recent, setRecent] = useState<{
    url: string;
    width: number;
    height: number;
  }>();
  const [showPreview, setShowPreview] = useState(false);
  useEffect(() => {
    if (recent) return () => URL.revokeObjectURL(recent.url);
  }, [recent]);
  return {
    businesses,
    setBusinesses,
    selected,
    select,
    instructions,
    setInstructions,
    file,
    setFile,
    preset,
    setPreset,
    width,
    setWidth,
    height,
    setHeight,
    generation,
    setGeneration,
    lock,
    error,
    setError,
    recent,
    setRecent,
    showPreview,
    setShowPreview,
  };
}
const Context = createContext<ReturnType<typeof useStateForVisit> | null>(null);
export function useVisit() {
  const visit = useContext(Context);
  if (!visit) throw new Error("Missing visit context");
  return visit;
}
export default function Visit({ children }: { children: ReactNode }) {
  const state = useStateForVisit();
  return <Context.Provider value={state}>{children}</Context.Provider>;
}
