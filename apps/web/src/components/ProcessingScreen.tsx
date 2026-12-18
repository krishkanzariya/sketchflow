import { useEffect, useState } from "react";

import { assetUrl } from "../api";
import { useAppStore } from "../store";
import { BrandMark, Icon } from "./Icon";

const STAGES: { key: string; label: string; hint: string }[] = [
  { key: "preprocess", label: "Prepare the photo", hint: "Resize and balance" },
  { key: "segment", label: "Find the subject", hint: "Separate figure from ground" },
  { key: "classify", label: "Read the scene", hint: "Person, animal or place" },
  { key: "guides", label: "Block the frame", hint: "Proportions and gesture" },
  { key: "masses", label: "Build big shapes", hint: "Head, ribcage, hips" },
  { key: "lineart", label: "Draw clean lines", hint: "Contours from the photo" },
  { key: "tone", label: "Add values", hint: "Light, midtone, shadow" },
  { key: "colour", label: "Mix the palette", hint: "Flat colour blocks" },
  { key: "done", label: "Finish the lesson", hint: "Write the instructions" },
];

const TIPS = [
  "Start with the big shapes. Details are easy once the proportions are right.",
  "Use the blue strokes to check exactly what changed since the last step.",
  "Fade the photo underneath your drawing to compare angles and distances.",
  "Zoom in for eyes and hands, then zoom out to check the whole pose.",
  "Draw lightly at first and save your darkest marks for the final pass.",
  "Every drawing is just a series of small, simple decisions.",
];

export function ProcessingScreen() {
  const project = useAppStore((state) => state.project);
  const previewUrl = useAppStore((state) => state.previewUrl);
  const error = useAppStore((state) => state.error);
  const goHome = useAppStore((state) => state.goHome);
  const setPlaying = useAppStore((state) => state.setPlaying);
  const [tip, setTip] = useState(0);

  useEffect(() => {
    const timer = window.setInterval(() => setTip((value) => (value + 1) % TIPS.length), 5200);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    // A background poll may have flipped us back into processing; stop playback.
    setPlaying(false);
  }, [setPlaying]);

  const failed = Boolean(error) || project?.status === "error";
  const progress = project?.progress;
  const percent = failed ? 100 : Math.max(3, Math.min(100, progress?.percent ?? 3));
  const activeIndex = failed
    ? STAGES.length - 1
    : Math.max(
        0,
        STAGES.findIndex((stage) => stage.key === (progress?.stage ?? "preprocess")),
      );
  const image = previewUrl ?? assetUrl(project?.photoUrl);

  return (
    <div className="min-h-dvh">
      <header className="mx-auto flex max-w-5xl items-center justify-between px-5 py-5">
        <div className="flex items-center gap-3">
          <BrandMark className="h-8 w-8" />
          <p className="font-display text-lg tracking-tight">SketchHelper</p>
        </div>
        <button
          type="button"
          onClick={goHome}
          className="rounded-full border border-ink/10 bg-white/70 px-4 py-2 text-sm font-medium text-graphite transition hover:border-ink/25 hover:text-ink"
        >
          Cancel
        </button>
      </header>

      <main className="mx-auto max-w-5xl px-5 pb-20 pt-2 sm:pt-6">
        <div className="grid gap-6 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] lg:gap-8">
          <div className="animate-fade-up rounded-[26px] border border-ink/10 bg-white/70 p-2 shadow-paper">
            <div className="relative overflow-hidden rounded-[20px] bg-parchment">
              {image ? (
                <img
                  src={image}
                  alt="Your reference"
                  className="aspect-[4/5] w-full object-cover sm:aspect-[4/3] lg:aspect-[4/5]"
                />
              ) : (
                <div className="aspect-[4/5] w-full animate-pulse-soft bg-parchment sm:aspect-[4/3] lg:aspect-[4/5]" />
              )}
              <div className="absolute inset-0 bg-gradient-to-t from-ink/60 via-ink/0 to-ink/0" />
              <div className="absolute inset-x-0 bottom-0 p-4 text-paper">
                <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-paper/70">
                  {failed ? "Interrupted" : "Studying your photo"}
                </p>
                <p className="mt-1 font-display text-xl leading-tight">
                  {failed
                    ? "This one was tricky."
                    : activeIndex >= 4
                      ? "Breaking it into teachable steps…"
                      : "Finding the best way in…"}
                </p>
              </div>
              {!failed ? (
                <span className="absolute right-3 top-3 inline-flex items-center gap-2 rounded-full bg-ink/55 px-3 py-1.5 text-[11px] font-medium text-paper backdrop-blur">
                  <span className="h-1.5 w-1.5 animate-pulse-soft rounded-full bg-emerald-300" />
                  Working
                </span>
              ) : null}
            </div>
          </div>

          <div className="animate-fade-up rounded-[26px] border border-ink/10 bg-white/80 p-5 shadow-paper sm:p-7">
            {failed ? (
              <div className="flex h-full flex-col justify-center py-6">
                <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-red-50 text-red-600">
                  <Icon name="alert" className="h-6 w-6" />
                </span>
                <h1 className="mt-5 font-display text-3xl">We couldn&apos;t finish this drawing</h1>
                <p className="mt-3 max-w-md text-sm leading-relaxed text-graphite">
                  {error ??
                    project?.error ??
                    "The photo may be blurry, very small or contain several subjects. A sharper photo of one subject works best."}
                </p>
                <div className="mt-6 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={goHome}
                    className="rounded-full bg-ink px-5 py-2.5 text-sm font-semibold text-paper transition hover:bg-ink/90"
                  >
                    Try another photo
                  </button>
                  <span className="inline-flex items-center rounded-full border border-ink/10 px-4 py-2.5 text-xs text-graphite">
                    Needs: sharp, one clear subject, good light
                  </span>
                </div>
              </div>
            ) : (
              <>
                <div className="flex items-baseline justify-between gap-4">
                  <div>
                    <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-accent">
                      Step by step
                    </p>
                    <h1 className="mt-2 font-display text-3xl leading-tight">
                      {progress?.label ?? "Warming up the pencil"}
                    </h1>
                  </div>
                  <span className="font-mono text-2xl tabular-nums text-graphite">{percent}%</span>
                </div>

                <div
                  className="mt-5 h-2 overflow-hidden rounded-full bg-parchment"
                  role="progressbar"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={percent}
                  aria-label="Drawing progress"
                >
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-ink via-ink to-accent transition-[width] duration-700 ease-out"
                    style={{ width: `${percent}%` }}
                  />
                </div>

                <ol className="mt-6 space-y-1">
                  {STAGES.map((stage, index) => {
                    const done = index < activeIndex;
                    const active = index === activeIndex;
                    return (
                      <li
                        key={stage.key}
                        className={`flex items-center gap-3 rounded-xl px-3 py-2 transition ${
                          active ? "bg-parchment/70" : "opacity-70"
                        }`}
                      >
                        <span
                          className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-[10px] font-semibold ${
                            done
                              ? "border-ink bg-ink text-paper"
                              : active
                                ? "border-accent bg-accent text-white"
                                : "border-ink/15 bg-white/50 text-graphite/60"
                          }`}
                        >
                          {done ? (
                            <Icon name="check" className="h-3 w-3" />
                          ) : active ? (
                            <span className="h-1.5 w-1.5 animate-pulse-soft rounded-full bg-white" />
                          ) : (
                            String(index + 1).padStart(2, "0")
                          )}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span
                            className={`block truncate text-sm ${
                              active ? "font-semibold text-ink" : "text-graphite"
                            }`}
                          >
                            {stage.label}
                          </span>
                          <span className="block truncate text-[11px] text-graphite/60">
                            {stage.hint}
                          </span>
                        </span>
                        {active ? (
                          <span className="text-[11px] font-medium text-accent">now</span>
                        ) : null}
                      </li>
                    );
                  })}
                </ol>

                <div className="mt-6 rounded-2xl border border-ink/10 bg-paper/80 p-4">
                  <div className="flex items-start gap-3">
                    <Icon name="spark" className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                    <div>
                      <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-graphite/70">
                        While you wait
                      </p>
                      <p className="mt-1 text-sm leading-relaxed text-ink">{TIPS[tip]}</p>
                    </div>
                  </div>
                </div>

                <p className="mt-4 text-center text-[11px] text-graphite/60">
                  Usually 10–40 seconds · you can keep this tab open
                </p>
              </>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
