import { useEffect, useState, useRef } from "react";
import { Mic, Square } from "lucide-react";

interface Recognition {
  lang: string;
  interimResults: boolean;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: (e: {
    results: ArrayLike<ArrayLike<{ transcript: string }>>;
  }) => void;
  onerror: (e: { error: string }) => void;
  onend: () => void;
}
type Recognizer = new () => Recognition;
export default function Voice({ append }: { append: (s: string) => void }) {
  const current = useRef<Recognition | null>(null);
  const [listening, setListening] = useState(false);
  const [hint, setHint] = useState("");
  function toggle() {
    if (current.current) {
      current.current.stop();
      return;
    }
    const host = window as Window & {
      SpeechRecognition?: Recognizer;
      webkitSpeechRecognition?: Recognizer;
    };
    const Recognize = host.SpeechRecognition || host.webkitSpeechRecognition;
    if (!Recognize) {
      setHint(
        "Voice input isn’t supported in this browser. Type your instructions instead.",
      );
      return;
    }
    try {
      const instance = new Recognize();
      current.current = instance;
      instance.lang = "en-US";
      instance.interimResults = false;
      instance.onresult = (e) => {
        if (current.current === instance) append(e.results[0][0].transcript);
      };
      instance.onerror = (e) => {
        if (current.current === instance)
          setHint(
            ["not-allowed", "service-not-allowed"].includes(e.error)
              ? "Microphone access denied. Allow access or type your instructions."
              : "Voice input unavailable. Try again or type your instructions.",
          );
      };
      instance.onend = () => {
        if (current.current === instance) {
          current.current = null;
          setListening(false);
        }
      };
      instance.start();
      setListening(true);
      setHint("");
    } catch {
      current.current = null;
      setListening(false);
      setHint("Voice input unavailable. Type your instructions instead.");
    }
  }
  useEffect(
    () => () => {
      const instance = current.current;
      current.current = null;
      instance?.abort();
    },
    [],
  );
  return (
    <div className="voice">
      <button
        type="button"
        aria-label={listening ? "Stop listening" : "Voice input"}
        aria-pressed={listening}
        title="Dictate using your browser’s speech service"
        onClick={toggle}
      >
        {listening ? <Square /> : <Mic />}
      </button>
      {(hint || listening) && <p role="status">{hint || "Listening…"}</p>}
    </div>
  );
}
