import { useEffect, useRef, useState } from "react";
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  SlidersHorizontal,
} from "lucide-react";
import { formats, type Format } from "./api";

function preset(
  label: string,
  format: Format,
  ratio: string,
  width: number = formats[format][1],
  height: number = formats[format][2],
) {
  return { label, format, ratio, width, height };
}
export const presets = [
  preset("Square", "instagram_square", "1:1"),
  preset("Portrait", "instagram_portrait", "4:5"),
  preset("Story", "instagram_story", "9:16"),
  preset("Landscape", "custom", "16:9", 1920, 1080),
  preset("Print", "a4", "A4"),
  preset("Custom", "custom", "Custom"),
  preset("WhatsApp Status", "custom", "9:16", 1080, 1920),
  preset("WhatsApp Sharing", "whatsapp", "1:1"),
  preset("Portrait Poster", "custom", "4:5"),
  preset("Square Poster", "custom", "1:1", 1080, 1080),
];

export default function Ratio({
  selected,
  choose,
}: {
  selected: number;
  choose: (index: number) => void;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const strip = useRef<HTMLDivElement>(null);
  const drag = useRef<{ start: number; left: number; moving: boolean } | null>(
    null,
  );
  function close() {
    setOpen(false);
    trigger.current?.focus({ preventScroll: true });
  }
  useEffect(() => {
    if (!open) return;
    const outside = (e: Event) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    const current = strip.current?.querySelector<HTMLButtonElement>(
      "[aria-pressed=true]",
    );
    current?.focus({ preventScroll: true });
    current?.scrollIntoView({ block: "nearest", inline: "nearest" });
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      drag.current = null;
    };
  }, [open]);
  const active = presets[selected];
  return (
    <div
      ref={root}
      onKeyDown={(e) => {
        if (open && e.key === "Escape") {
          e.preventDefault();
          close();
        }
      }}
    >
      <button
        type="button"
        ref={trigger}
        className="ratio-trigger"
        aria-expanded={open}
        aria-controls={open ? "ratio-options" : undefined}
        aria-label={"Ratio " + presets[selected].ratio}
        onClick={() => setOpen(!open)}
      >
        <span>Ratio</span>
        {presets[selected].ratio}
        <ChevronDown />
      </button>
      {open && (
        <div id="ratio-options" role="group" aria-label="Poster ratio">
          <div className="row">
            <strong>
              {active.label}{" "}
              {active.label !== "Custom" && (
                <small>
                  {active.width} × {active.height}
                </small>
              )}
            </strong>
            <div className="tools">
              {[-1, 1].map((dir) => (
                <button
                  type="button"
                  key={dir}
                  aria-label={dir < 0 ? "Previous ratios" : "More ratios"}
                  onClick={() => strip.current?.scrollBy({ left: dir * 148 })}
                >
                  {dir < 0 ? <ChevronLeft /> : <ChevronRight />}
                </button>
              ))}
            </div>
          </div>
          <div
            className="ratio-strip"
            ref={strip}
            onPointerDown={(e) => {
              if (e.pointerType === "mouse" && e.button === 0)
                drag.current = {
                  start: e.clientX,
                  left: e.currentTarget.scrollLeft,
                  moving: false,
                };
            }}
            onPointerMove={(e) => {
              const d = drag.current;
              if (!d || !(e.buttons & 1)) return;
              const distance = d.start - e.clientX;
              if (!d.moving && Math.abs(distance) > 5) {
                d.moving = true;
                e.currentTarget.setPointerCapture(e.pointerId);
              }
              if (d.moving) e.currentTarget.scrollLeft = d.left + distance;
            }}
            onPointerUp={() => {
              drag.current = null;
            }}
            onPointerCancel={() => {
              drag.current = null;
            }}
            onPointerLeave={() => {
              if (!drag.current?.moving) drag.current = null;
            }}
            onKeyDown={(e) => {
              const list = Array.from(
                e.currentTarget.querySelectorAll("button"),
              );
              const i = list.indexOf(e.target as HTMLButtonElement);
              if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
                e.preventDefault();
                list[i + (e.key === "ArrowLeft" ? -1 : 1)]?.focus();
              }
            }}
          >
            {presets.map(({ label, ratio, width, height }, i) => (
              <button
                key={label}
                title={label}
                aria-label={ratio + " " + label}
                aria-pressed={i === selected}
                type="button"
                onClick={() => {
                  choose(i);
                  close();
                }}
              >
                <span className="sample-shape" aria-hidden="true">
                  {label === "Custom" ? (
                    <SlidersHorizontal />
                  ) : (
                    <i
                      style={{
                        width: (20 * width) / Math.max(width, height),
                        aspectRatio: width + "/" + height,
                      }}
                    />
                  )}
                </span>
                {ratio}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
