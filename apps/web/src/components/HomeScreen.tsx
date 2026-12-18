import { useRef, useState, type ChangeEvent, type DragEvent } from "react";

import { assetUrl } from "../api";
import { useAppStore } from "../store";
import type { StepCount, SubjectType } from "../types";
import { formatFileSize, subjectLabel } from "../utils";
import { BrandMark, Icon } from "./Icon";
import { InstallBanner } from "./InstallBanner";

const subjects: { value: SubjectType; label: string; hint: string }[] = [
  { value: "auto", label: "Auto", hint: "Detect" },
  { value: "person", label: "Person", hint: "Portrait" },
  { value: "animal", label: "Animal", hint: "Pet" },
  { value: "place", label: "Place", hint: "Scene" },
];

function Segmented<T extends string | number>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; label: string; hint?: string }[];
  onChange: (value: T) => void;
}) {
  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between">
        <span className="text-xs font-semibold uppercase tracking-[0.14em] text-graphite">{label}</span>
      </div>
      <div className="grid grid-flow-col auto-cols-fr gap-1 rounded-xl bg-parchment/80 p-1">
        {options.map((option) => {
          const active = option.value === value;
          return (
            <button
              key={String(option.value)}
              type="button"
              onClick={() => onChange(option.value)}
              className={`rounded-lg px-2 py-2 text-center text-sm transition ${
                active
                  ? "bg-white font-semibold text-ink shadow-sm"
                  : "text-graphite hover:bg-white/50"
              }`}
            >
              <span className="block leading-tight">{option.label}</span>
              {option.hint ? (
                <span className="mt-0.5 block text-[10px] uppercase tracking-wider text-graphite/70">
                  {option.hint}
                </span>
              ) : null}
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function HomeScreen() {
  const options = useAppStore((state) => state.options);
  const setOptions = useAppStore((state) => state.setOptions);
  const file = useAppStore((state) => state.file);
  const previewUrl = useAppStore((state) => state.previewUrl);
  const chooseFile = useAppStore((state) => state.chooseFile);
  const clearFile = useAppStore((state) => state.clearFile);
  const startProject = useAppStore((state) => state.startProject);
  const uploading = useAppStore((state) => state.uploading);
  const error = useAppStore((state) => state.error);
  const history = useAppStore((state) => state.history);
  const openHistory = useAppStore((state) => state.openHistory);
  const removeHistory = useAppStore((state) => state.removeHistory);

  const fileInput = useRef<HTMLInputElement>(null);
  const cameraInput = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const acceptFile = (candidate: File | undefined) => {
    if (!candidate) return;
    setLocalError(null);
    if (!candidate.type.startsWith("image/")) {
      setLocalError("Choose a JPG, PNG, WebP or HEIC photo.");
      return;
    }
    if (candidate.size > 20 * 1024 * 1024) {
      setLocalError("That photo is over 20 MB. Try a smaller one.");
      return;
    }
    chooseFile(candidate);
  };

  const onFileInput = (event: ChangeEvent<HTMLInputElement>) => {
    acceptFile(event.target.files?.[0]);
    event.target.value = "";
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    acceptFile(event.dataTransfer.files?.[0]);
  };

  const submit = () => {
    if (!file || uploading) return;
    void startProject();
  };

  const visibleError = localError ?? error;

  return (
    <div className="min-h-dvh">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 pb-5 pt-[calc(1.25rem+env(safe-area-inset-top))] sm:pb-6 sm:pt-[calc(1.5rem+env(safe-area-inset-top))]">
        <div className="flex items-center gap-3">
          <BrandMark />
          <div className="leading-tight">
            <p className="font-display text-xl tracking-tight">SketchHelper</p>
            <p className="text-[11px] uppercase tracking-[0.18em] text-graphite/70">
              Draw what you see
            </p>
          </div>
        </div>
        <nav className="flex items-center gap-1 text-sm text-graphite sm:gap-4">
          <a className="hidden rounded-full px-3 py-2 transition hover:bg-white/70 hover:text-ink sm:block" href="#how">
            How it works
          </a>
          <a className="hidden rounded-full px-3 py-2 transition hover:bg-white/70 hover:text-ink sm:block" href="#history">
            History
          </a>
          <span className="ml-1 inline-flex items-center gap-1.5 rounded-full border border-ink/10 bg-white/60 px-3 py-1.5 text-xs font-medium text-graphite">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
            Self-hosted
          </span>
        </nav>
      </header>

      <main className="mx-auto max-w-6xl px-5 pb-24">
        <section className="grid items-start gap-10 pt-4 sm:pt-8 lg:grid-cols-[1.05fr_minmax(400px,0.95fr)] lg:gap-14 lg:pt-12">
          <div className="order-2 animate-fade-up lg:order-1">
            <span className="inline-flex items-center gap-2 rounded-full border border-ink/10 bg-white/70 px-3 py-1.5 text-[11px] font-semibold uppercase tracking-[0.16em] text-graphite">
              <Icon name="spark" className="h-3.5 w-3.5 text-accent" />
              Photo to drawing lesson
            </span>
            <h1 className="mt-6 font-display text-[clamp(2.7rem,6.2vw,4.8rem)] leading-[0.97] tracking-[-0.025em] text-ink">
              Learn to draw
              <span className="relative ml-3 inline-block text-accent">
                anything
                <svg
                  className="absolute -bottom-2 left-0 h-3 w-full text-accent/30"
                  viewBox="0 0 200 12"
                  preserveAspectRatio="none"
                  aria-hidden="true"
                >
                  <path d="M2 9C45 3 120 3 198 7" fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" />
                </svg>
              </span>{" "}
              you can photograph.
            </h1>
            <p className="mt-6 max-w-xl text-base leading-relaxed text-graphite sm:text-lg">
              Upload a photo of a person, animal or place. SketchHelper breaks it into a
              teachable sequence — construction lines, clean line art, values and flat
              colour — with each new stroke highlighted.
            </p>

            <ul className="mt-8 grid max-w-xl gap-x-8 gap-y-4 text-sm text-graphite sm:grid-cols-2">
              {[
                ["01", "Five-pass method", "Frame, masses, edges, then finish."],
                ["02", "New strokes in blue", "See exactly what each step adds."],
                ["03", "Trace over the photo", "Fade the reference underneath."],
                ["04", "Export and draw", "PDF worksheet, image set or GIF."],
              ].map(([number, title, copy]) => (
                <li key={number} className="flex gap-3">
                  <span className="mt-0.5 font-mono text-[11px] font-semibold text-accent">{number}</span>
                  <span>
                    <span className="block font-semibold text-ink">{title}</span>
                    <span className="mt-0.5 block text-graphite/80">{copy}</span>
                  </span>
                </li>
              ))}
            </ul>

            <div className="mt-9 flex flex-wrap items-center gap-3 text-xs text-graphite/80">
              <span className="flex -space-x-1.5">
                {["#e0b592", "#8a8e7a", "#3f453b"].map((color) => (
                  <span
                    key={color}
                    className="h-6 w-6 rounded-full border-2 border-paper"
                    style={{ backgroundColor: color }}
                  />
                ))}
              </span>
              <span>People · animals · places</span>
              <span className="text-graphite/40">/</span>
              <span>6, 10 or 14 steps</span>
              <span className="text-graphite/40">/</span>
              <span>Photos removed after 24h</span>
            </div>
          </div>

          <div className="order-1 lg:order-2 lg:sticky lg:top-6">
            <div className="rounded-[26px] border border-ink/10 bg-white/80 p-2 shadow-lift backdrop-blur">
              <div className="rounded-[20px] bg-paper/90 p-4 sm:p-5">
                <input
                  ref={fileInput}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={onFileInput}
                />
                <input
                  ref={cameraInput}
                  type="file"
                  accept="image/*"
                  capture="environment"
                  className="hidden"
                  onChange={onFileInput}
                />

                {!file ? (
                  <div
                    onDragOver={(event) => {
                      event.preventDefault();
                      setDragging(true);
                    }}
                    onDragLeave={() => setDragging(false)}
                    onDrop={onDrop}
                    className={`flex min-h-[260px] flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-8 text-center transition sm:min-h-[320px] sm:py-10 ${
                      dragging ? "border-accent bg-accentSoft/40" : "border-ink/15 bg-white/50"
                    }`}
                  >
                    <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-ink text-paper shadow-lg">
                      <Icon name="camera" className="h-6 w-6" />
                    </div>
                    <h2 className="mt-5 font-display text-2xl">Start with a photo</h2>
                    <p className="mt-2 max-w-[280px] text-sm leading-relaxed text-graphite">
                      Take a photo, choose one from your gallery, or drop an image here.
                    </p>
                    <div className="mt-6 flex flex-wrap justify-center gap-2">
                      <button
                        type="button"
                        onClick={() => cameraInput.current?.click()}
                        className="inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-semibold text-paper transition hover:bg-ink/90"
                      >
                        <Icon name="camera" className="h-4 w-4" />
                        Take a photo
                      </button>
                      <button
                        type="button"
                        onClick={() => fileInput.current?.click()}
                        className="inline-flex items-center gap-2 rounded-full border border-ink/15 bg-white px-4 py-2.5 text-sm font-medium text-ink transition hover:border-ink/30"
                      >
                        <Icon name="upload" className="h-4 w-4" />
                        Choose from gallery
                      </button>
                    </div>
                    <p className="mt-5 text-[11px] uppercase tracking-[0.14em] text-graphite/60">
                      JPG · PNG · WebP · HEIC · max 20 MB
                    </p>
                  </div>
                ) : (
                  <div>
                    <div className="relative overflow-hidden rounded-2xl border border-ink/10 bg-ink/5">
                      <img
                        src={previewUrl ?? ""}
                        alt="Selected reference"
                        className="h-56 w-full object-cover sm:h-64"
                      />
                      <div className="absolute inset-x-0 bottom-0 flex items-center justify-between gap-3 bg-gradient-to-t from-ink/70 to-transparent px-3 pb-3 pt-10 text-white">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium">{file.name}</p>
                          <p className="text-xs text-white/70">{formatFileSize(file.size)}</p>
                        </div>
                        <button
                          type="button"
                          onClick={clearFile}
                          className="rounded-full bg-white/15 p-2 backdrop-blur transition hover:bg-white/25"
                          aria-label="Remove photo"
                        >
                          <Icon name="close" className="h-4 w-4" />
                        </button>
                      </div>
                    </div>

                    <div className="mt-5 space-y-5">
                      <Segmented
                        label="Subject"
                        value={options.subjectType}
                        options={subjects}
                        onChange={(value) => setOptions({ subjectType: value })}
                      />
                      <div className="grid gap-4 sm:grid-cols-2">
                        <Segmented
                          label="Steps"
                          value={options.stepCount}
                          options={[
                            { value: 6, label: "6", hint: "Quick" },
                            { value: 10, label: "10", hint: "Classic" },
                            { value: 14, label: "14", hint: "Detailed" },
                          ]}
                          onChange={(value) => setOptions({ stepCount: value as StepCount })}
                        />
                        <Segmented
                          label="Finish"
                          value={options.style}
                          options={[
                            { value: "pencil", label: "Pencil" },
                            { value: "ink", label: "Ink" },
                          ]}
                          onChange={(value) => setOptions({ style: value as "pencil" | "ink" })}
                        />
                      </div>

                      <button
                        type="button"
                        onClick={() => setOptions({ includeColour: !options.includeColour })}
                        className="flex w-full items-center justify-between rounded-xl border border-ink/10 bg-white/60 px-4 py-3 text-left transition hover:border-ink/20"
                      >
                        <span>
                          <span className="block text-sm font-semibold text-ink">Colour pass</span>
                          <span className="mt-0.5 block text-xs text-graphite">
                            Add flat colour and a final coloured drawing.
                          </span>
                        </span>
                        <span
                          className={`relative h-6 w-11 shrink-0 rounded-full transition ${
                            options.includeColour ? "bg-accent" : "bg-ink/15"
                          }`}
                        >
                          <span
                            className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition ${
                              options.includeColour ? "left-[22px]" : "left-0.5"
                            }`}
                          />
                        </span>
                      </button>
                    </div>

                    {visibleError ? (
                      <p className="mt-4 flex items-start gap-2 rounded-xl bg-red-50 px-3 py-2.5 text-sm text-red-700">
                        <Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0" />
                        {visibleError}
                      </p>
                    ) : null}

                    <button
                      type="button"
                      onClick={submit}
                      disabled={uploading}
                      className="mt-5 flex w-full items-center justify-center gap-2 rounded-xl bg-ink px-5 py-3.5 text-sm font-semibold text-paper transition hover:bg-ink/90 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {uploading ? (
                        <>
                          <span className="h-4 w-4 animate-spin rounded-full border-2 border-paper/30 border-t-paper" />
                          Sending photo…
                        </>
                      ) : (
                        <>
                          Create my drawing lesson
                          <Icon name="arrow-right" className="h-4 w-4" />
                        </>
                      )}
                    </button>
                    <p className="mt-3 text-center text-[11px] text-graphite/60">
                      {subjectLabel(options.subjectType)} · {options.stepCount} steps ·{" "}
                      {options.style === "pencil" ? "Pencil" : "Ink"}
                      {options.includeColour ? " · Colour" : ""}
                    </p>
                  </div>
                )}
              </div>
            </div>
            <p className="mt-3 px-2 text-center text-[11px] leading-relaxed text-graphite/60">
              Your photo is used to build the lesson, then deleted automatically.
            </p>
          </div>
        </section>

        <section id="how" className="mt-24 scroll-mt-8">
          <div className="flex items-end justify-between gap-6">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-accent">The method</p>
              <h2 className="mt-2 font-display text-3xl sm:text-4xl">Built the way artists build a drawing.</h2>
            </div>
            <span className="hidden text-sm text-graphite sm:block">Five passes · vector first</span>
          </div>
          <div className="mt-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {[
              {
                number: "01",
                icon: "grid" as const,
                title: "Frame",
                copy: "Box the subject, find the focal point and sweep the gesture line. Nothing is drawn twice by accident.",
              },
              {
                number: "02",
                icon: "layers" as const,
                title: "Primary masses",
                copy: "Head, ribcage and pelvis; chest and haunch for animals; ridge and waterline for places.",
              },
              {
                number: "03",
                icon: "pencil" as const,
                title: "Secondary shapes",
                copy: "Neck, limbs, features and joints. Keep the smaller shapes light and provisional.",
              },
              {
                number: "04",
                icon: "eye" as const,
                title: "Refine edges",
                copy: "Replace the construction with the real contour and vary the line weight around the form.",
              },
              {
                number: "05",
                icon: "spark" as const,
                title: "Finish",
                copy: "Add texture, value and optional flat colour. Stop before the drawing becomes overworked.",
              },
            ].map((item) => (
              <article key={item.number} className="rounded-2xl border border-ink/10 bg-white/60 p-5 transition hover:border-ink/20 hover:bg-white/80">
                <div className="flex items-center justify-between">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-parchment text-ink">
                    <Icon name={item.icon} className="h-5 w-5" />
                  </div>
                  <span className="font-mono text-[11px] text-graphite/50">{item.number}</span>
                </div>
                <h3 className="mt-4 font-display text-lg">{item.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-graphite">{item.copy}</p>
              </article>
            ))}
          </div>
        </section>

        <section id="history" className="mt-24 scroll-mt-8">
          <div className="flex items-end justify-between">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-accent">On this device</p>
              <h2 className="mt-2 font-display text-3xl sm:text-4xl">Recent drawings</h2>
            </div>
            <span className="text-xs text-graphite/60">{history.length} saved</span>
          </div>

          {history.length === 0 ? (
            <div className="mt-6 flex flex-col items-center justify-center rounded-2xl border border-dashed border-ink/15 bg-white/40 px-6 py-12 text-center">
              <Icon name="history" className="h-6 w-6 text-graphite/50" />
              <p className="mt-3 text-sm font-medium text-ink">Your lessons will appear here</p>
              <p className="mt-1 max-w-sm text-sm text-graphite">
                History stays in this browser. The rendered pages live on the server for 24 hours.
              </p>
            </div>
          ) : (
            <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
              {history.map((item) => (
                <div
                  key={item.id}
                  className="group relative overflow-hidden rounded-2xl border border-ink/10 bg-white/70 transition hover:-translate-y-0.5 hover:border-ink/25 hover:shadow-paper"
                >
                  <button
                    type="button"
                    onClick={() => void openHistory(item.id)}
                    className="block w-full text-left"
                  >
                    <div className="aspect-[4/3] overflow-hidden bg-parchment">
                      <img
                        src={assetUrl(item.thumbnail)}
                        alt=""
                        loading="lazy"
                        className="h-full w-full object-cover transition duration-500 group-hover:scale-[1.03]"
                        onError={(event) => {
                          event.currentTarget.style.opacity = "0";
                        }}
                      />
                    </div>
                    <div className="p-3">
                      <p className="text-sm font-semibold">{subjectLabel(item.subjectType)}</p>
                      <p className="mt-0.5 text-[11px] text-graphite/70">
                        {item.stepCount} steps · {new Date(item.createdAt).toLocaleDateString()}
                      </p>
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => removeHistory(item.id)}
                    className="absolute right-2 top-2 rounded-full bg-white/80 p-1.5 text-graphite opacity-0 backdrop-blur transition hover:text-red-600 group-hover:opacity-100"
                    aria-label="Remove from history"
                  >
                    <Icon name="trash" className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </main>

      <footer className="border-t border-ink/10">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 px-5 pb-[calc(2rem+env(safe-area-inset-bottom))] pt-8 text-xs text-graphite/70 sm:flex-row">
          <div className="flex items-center gap-2">
            <BrandMark className="h-5 w-5" />
            <span>SketchHelper · a drawing lesson from any photo.</span>
          </div>
          <div className="flex items-center gap-4">
            <span>OpenCV + FastAPI</span>
            <span className="h-1 w-1 rounded-full bg-ink/20" />
            <span>Vector output</span>
            <span className="h-1 w-1 rounded-full bg-ink/20" />
            <span>No accounts</span>
          </div>
        </div>
      </footer>

      <InstallBanner />
    </div>
  );
}
