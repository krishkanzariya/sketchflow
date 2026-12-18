import {
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";

import { assetUrl, exportUrl } from "../api";
import { useAppStore } from "../store";
import type { ExportFormat } from "../types";
import { PHASE_ORDER, phaseProgress, subjectLabel } from "../utils";
import { BrandMark, Icon } from "./Icon";

const PHASE_TIP: Record<string, string> = {
  "Frame & focal point":
    "Squint: find the biggest shape and the one point you want the viewer to see first.",
  "Primary masses": "Compare the big shapes to each other, not to the details.",
  "Secondary shapes": "Add only what changes the silhouette; keep construction light.",
  "Refine edges & line weight":
    "Press harder where a form turns away, lighter along the lit edges.",
  "Texture, value & detail":
    "Group values first, then add texture only where it supports the focal point.",
};

const EXPORTS: { format: ExportFormat; label: string; copy: string; icon: "download" | "layers" | "play" }[] = [
  { format: "pdf", label: "PDF worksheet", copy: "All steps on printable pages", icon: "download" },
  { format: "zip", label: "Image set (ZIP)", copy: "Every step as SVG + PNG", icon: "layers" },
  { format: "gif", label: "Animated GIF", copy: "A timelapse of the lesson", icon: "play" },
];

function GridOverlay() {
  return (
    <svg className="pointer-events-none absolute inset-0 h-full w-full" aria-hidden="true">
      {[100 / 3, 200 / 3].map((value) => (
        <line
          key={`v-${value}`}
          x1={`${value}%`}
          y1="0"
          x2={`${value}%`}
          y2="100%"
          stroke="rgba(29,78,216,0.32)"
          strokeWidth={1.5}
          strokeDasharray="5 7"
          vectorEffect="non-scaling-stroke"
        />
      ))}
      {[100 / 3, 200 / 3].map((value) => (
        <line
          key={`h-${value}`}
          x1="0"
          y1={`${value}%`}
          x2="100%"
          y2={`${value}%`}
          stroke="rgba(29,78,216,0.32)"
          strokeWidth={1.5}
          strokeDasharray="5 7"
          vectorEffect="non-scaling-stroke"
        />
      ))}
      <rect
        x="0"
        y="0"
        width="100%"
        height="100%"
        fill="none"
        stroke="rgba(29,78,216,0.22)"
        strokeWidth={1.5}
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

export function ViewerScreen() {
  const project = useAppStore((state) => state.project);
  const steps = useAppStore((state) => state.steps);
  const payload = useAppStore((state) => state.stepsPayload);
  const currentStep = useAppStore((state) => state.currentStep);
  const overlayOpacity = useAppStore((state) => state.overlayOpacity);
  const showGrid = useAppStore((state) => state.showGrid);
  const photoOnly = useAppStore((state) => state.photoOnly);
  const playing = useAppStore((state) => state.playing);
  const zoom = useAppStore((state) => state.zoom);
  const pan = useAppStore((state) => state.pan);

  const goHome = useAppStore((state) => state.goHome);
  const setStep = useAppStore((state) => state.setStep);
  const nextStep = useAppStore((state) => state.nextStep);
  const prevStep = useAppStore((state) => state.prevStep);
  const setOverlay = useAppStore((state) => state.setOverlay);
  const toggleGrid = useAppStore((state) => state.toggleGrid);
  const togglePhotoOnly = useAppStore((state) => state.togglePhotoOnly);
  const setPlaying = useAppStore((state) => state.setPlaying);
  const setZoom = useAppStore((state) => state.setZoom);
  const panBy = useAppStore((state) => state.panBy);
  const resetView = useAppStore((state) => state.resetView);

  const stageRef = useRef<HTMLDivElement>(null);
  const thumbsRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<{
    x: number;
    y: number;
    lastX: number;
    lastY: number;
  } | null>(null);
  const exportRef = useRef<HTMLDivElement>(null);
  const [exportOpen, setExportOpen] = useState(false);

  const total = steps?.length ?? 0;
  const step = steps?.[currentStep] ?? null;
  const projectId = project?.id ?? payload?.projectId ?? "";
  const style = project?.style ?? payload?.style ?? "pencil";
  const subject = project?.subjectType ?? payload?.subjectType ?? null;
  const includeColour = project?.includeColour ?? payload?.includeColour ?? false;
  const width = payload?.width ?? project?.width ?? 4;
  const height = payload?.height ?? project?.height ?? 3;
  const ratio = width / height;
  const palette = payload?.palette ?? project?.palette ?? [];

  const stepSource = step ? assetUrl(step.svgUrl) : "";
  const photoSource = assetUrl(payload?.photoUrl ?? project?.photoUrl);
  const isReference = step?.kind === "reference";
  const phase = phaseProgress(step?.phase);
  // Reference steps already bake the photo into the SVG. For every other step
  // the SVG has an opaque paper background, so multiply blending lets the
  // separately layered photo show through the paper while the ink stays dark.
  const showPhotoLayer = Boolean(photoSource) && !isReference;
  const blendStep = !photoOnly && !isReference && overlayOpacity > 0;

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [contenteditable='true']")) return;
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      if (event.key === "ArrowRight") {
        event.preventDefault();
        nextStep();
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        prevStep();
      } else if (event.key === " ") {
        event.preventDefault();
        setPlaying(!playing);
      } else if (event.key.toLowerCase() === "g") {
        toggleGrid();
      } else if (event.key.toLowerCase() === "p") {
        togglePhotoOnly();
      } else if (event.key.toLowerCase() === "r") {
        resetView();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [nextStep, prevStep, playing, setPlaying, toggleGrid, togglePhotoOnly, resetView]);

  useEffect(() => {
    if (!playing || total === 0) return;
    if (currentStep >= total - 1) {
      setPlaying(false);
      return;
    }
    const timer = window.setTimeout(() => nextStep(), 1500);
    return () => window.clearTimeout(timer);
  }, [playing, currentStep, total, nextStep, setPlaying]);

  useEffect(() => {
    const element = stageRef.current;
    if (!element) return;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const current = useAppStore.getState().zoom;
      setZoom(current * (event.deltaY < 0 ? 1.1 : 0.9));
    };
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, [setZoom, total]);

  useEffect(() => {
    if (!exportOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!exportRef.current?.contains(event.target as Node)) setExportOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [exportOpen]);

  useEffect(() => {
    resetView();
  }, [projectId, resetView]);

  // Keep the active thumbnail visible when stepping with the bottom bar,
  // without scrolling the page vertically.
  useEffect(() => {
    const row = thumbsRef.current;
    if (!row) return;
    const active = row.querySelector<HTMLElement>('[aria-current="step"]');
    if (!active) return;
    const rowRect = row.getBoundingClientRect();
    const activeRect = active.getBoundingClientRect();
    const target =
      row.scrollLeft + (activeRect.left - rowRect.left) - (row.clientWidth - activeRect.width) / 2;
    row.scrollTo({ left: Math.max(0, target), behavior: "smooth" });
  }, [currentStep]);

  if (!steps || steps.length === 0 || !step) {
    return (
      <div className="flex min-h-dvh flex-col items-center justify-center gap-4 px-6 text-center">
        <span className="h-8 w-8 animate-spin rounded-full border-2 border-ink/15 border-t-ink" />
        <p className="font-display text-2xl">Setting up your lesson…</p>
        <button
          type="button"
          onClick={goHome}
          className="rounded-full border border-ink/15 bg-white/70 px-4 py-2 text-sm font-medium text-graphite transition hover:text-ink"
        >
          Back to upload
        </button>
      </div>
    );
  }

  const showCanvas = () => {
    if (window.matchMedia("(max-width: 1023px)").matches) {
      stageRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  };

  const handleNext = () => {
    nextStep();
    showCanvas();
  };

  const handlePrev = () => {
    prevStep();
    showCanvas();
  };

  const handleSelect = (index: number) => {
    setStep(index);
    showCanvas();
  };

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    dragRef.current = {
      x: event.clientX,
      y: event.clientY,
      lastX: event.clientX,
      lastY: event.clientY,
    };
  };

  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    if (!drag) return;
    const dx = event.clientX - drag.lastX;
    const dy = event.clientY - drag.lastY;
    if (useAppStore.getState().zoom > 1) panBy(dx, dy);
    drag.lastX = event.clientX;
    drag.lastY = event.clientY;
  };

  const onPointerUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    dragRef.current = null;
    if (!drag) return;
    const dx = event.clientX - drag.x;
    const dy = event.clientY - drag.y;
    if (useAppStore.getState().zoom <= 1 && Math.abs(dx) > 55 && Math.abs(dy) < 60) {
      if (dx < 0) handleNext();
      else handlePrev();
    }
  };

  const stageWidth = `min(100%, ${Math.round(Math.max(ratio, 0.62) * 56)}vh)`;

  return (
    <div className="min-h-dvh">
      <header className="sticky top-0 z-30 border-b border-ink/10 bg-paper/85 pt-[env(safe-area-inset-top)] backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center gap-2 px-3 py-2.5 sm:gap-3 sm:px-5 sm:py-3">
          <button
            type="button"
            onClick={goHome}
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-graphite transition hover:bg-white/80 hover:text-ink"
            aria-label="Back to upload"
          >
            <Icon name="chevron-left" className="h-5 w-5" />
          </button>
          <BrandMark className="hidden h-8 w-8 sm:block" />
          <div className="min-w-0 flex-1">
            <p className="truncate font-display text-base leading-tight sm:text-lg">
              {subjectLabel(subject)} drawing lesson
            </p>
            <p className="truncate text-[11px] text-graphite/70">
              {style === "pencil" ? "Pencil" : "Ink"} · {total} steps
              {includeColour ? " · colour" : ""}
            </p>
          </div>

          <button
            type="button"
            onClick={goHome}
            className="hidden rounded-full border border-ink/10 bg-white/60 px-4 py-2 text-sm font-medium text-graphite transition hover:border-ink/25 hover:text-ink sm:inline-flex"
          >
            New photo
          </button>

          <div ref={exportRef} className="relative">
            <button
              type="button"
              onClick={() => setExportOpen((value) => !value)}
              className="inline-flex items-center gap-2 rounded-full bg-ink px-3.5 py-2 text-sm font-semibold text-paper transition hover:bg-ink/90 sm:px-4"
              aria-haspopup="menu"
              aria-expanded={exportOpen}
            >
              <Icon name="download" className="h-4 w-4" />
              <span className="hidden sm:inline">Export</span>
              <Icon name="chevron-down" className="h-3.5 w-3.5 opacity-70" />
            </button>
            {exportOpen ? (
              <div
                role="menu"
                className="absolute right-0 mt-2 w-[min(18rem,calc(100vw-1.5rem))] overflow-hidden rounded-2xl border border-ink/10 bg-white p-1.5 shadow-lift"
              >
                {EXPORTS.map((item) => (
                  <a
                    key={item.format}
                    href={exportUrl(projectId, item.format)}
                    download
                    role="menuitem"
                    onClick={() => setExportOpen(false)}
                    className="flex items-start gap-3 rounded-xl px-3 py-2.5 transition hover:bg-parchment/80"
                  >
                    <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-parchment text-ink">
                      <Icon name={item.icon} className="h-4 w-4" />
                    </span>
                    <span>
                      <span className="block text-sm font-semibold text-ink">{item.label}</span>
                      <span className="block text-[11px] text-graphite/70">{item.copy}</span>
                    </span>
                  </a>
                ))}
                <p className="px-3 pb-1 pt-2 text-[10px] leading-relaxed text-graphite/60">
                  Files are generated on demand and expire with the project after 24 hours.
                </p>
              </div>
            ) : null}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-3 pb-24 pt-4 sm:px-5 sm:pt-6 lg:pb-12">
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px] lg:gap-6">
          <section className="min-w-0">
            <div className="rounded-[26px] border border-ink/10 bg-white/60 p-2 shadow-paper sm:p-3">
              <div className="relative flex min-h-[300px] items-center justify-center overflow-hidden rounded-[20px] bg-parchment/70 p-2 sm:min-h-[380px] sm:p-4">
                <div
                  ref={stageRef}
                  onPointerDown={onPointerDown}
                  onPointerMove={onPointerMove}
                  onPointerUp={onPointerUp}
                  onPointerCancel={() => {
                    dragRef.current = null;
                  }}
                  onDoubleClick={() => (zoom > 1 ? resetView() : setZoom(2))}
                  className={`relative touch-none select-none overflow-hidden rounded-xl border border-ink/10 bg-white shadow-paper ${
                    zoom > 1 ? "cursor-grab active:cursor-grabbing" : "cursor-default"
                  }`}
                  style={{ width: stageWidth, aspectRatio: `${width} / ${height}` }}
                >
                  <div
                    className="absolute inset-0 origin-center"
                    style={{
                      transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
                    }}
                  >
                    {showPhotoLayer ? (
                      <img
                        src={photoSource}
                        alt="Reference photograph"
                        draggable={false}
                        className="absolute inset-0 h-full w-full object-contain transition-opacity duration-200"
                        style={{ opacity: photoOnly ? 1 : overlayOpacity / 100 }}
                      />
                    ) : null}
                    <img
                      key={step.svgUrl}
                      src={stepSource}
                      alt={`Step ${step.index}: ${step.title}`}
                      draggable={false}
                      className="absolute inset-0 h-full w-full object-contain transition-opacity duration-200"
                      style={{
                        opacity: photoOnly && !isReference ? 0 : 1,
                        mixBlendMode: blendStep ? "multiply" : "normal",
                      }}
                    />
                    {showGrid ? <GridOverlay /> : null}
                  </div>

                  <span className="pointer-events-none absolute left-2 top-2 rounded-full bg-ink/60 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-paper backdrop-blur">
                    {photoOnly ? "Photo" : `Step ${String(step.index).padStart(2, "0")}`}
                  </span>
                  {photoOnly ? null : (
                    <span className="pointer-events-none absolute right-2 top-2 rounded-full bg-white/80 px-2.5 py-1 text-[10px] font-medium text-graphite backdrop-blur">
                      {Math.round(overlayOpacity)}% reference
                    </span>
                  )}
                </div>

                <button
                  type="button"
                  onClick={handlePrev}
                  disabled={currentStep === 0}
                  aria-label="Previous step"
                  className="absolute left-1 top-1/2 flex h-10 w-10 -translate-y-1/2 items-center justify-center rounded-full border border-ink/10 bg-white/85 text-ink shadow-paper backdrop-blur transition hover:bg-white disabled:pointer-events-none disabled:opacity-30 sm:left-2 sm:h-11 sm:w-11"
                >
                  <Icon name="chevron-left" className="h-5 w-5" />
                </button>
                <button
                  type="button"
                  onClick={handleNext}
                  disabled={currentStep >= total - 1}
                  aria-label="Next step"
                  className="absolute right-1 top-1/2 flex h-10 w-10 -translate-y-1/2 items-center justify-center rounded-full border border-ink/10 bg-white/85 text-ink shadow-paper backdrop-blur transition hover:bg-white disabled:pointer-events-none disabled:opacity-30 sm:right-2 sm:h-11 sm:w-11"
                >
                  <Icon name="chevron-right" className="h-5 w-5" />
                </button>
              </div>
            </div>

            <div className="mt-3 flex items-center justify-between gap-3 px-1 text-[11px] text-graphite/60">
              <span className="truncate">
                Swipe or use ← → · double-tap to zoom · drag to pan when zoomed
              </span>
              <span className="hidden shrink-0 sm:inline">
                {step.newStrokeCount > 0
                  ? `${step.newStrokeCount} new line${step.newStrokeCount === 1 ? "" : "s"}`
                  : "Reference frame"}
                {step.fillCount > 0 ? ` · ${step.fillCount} fills` : ""}
              </span>
            </div>

            <div ref={thumbsRef} className="no-scrollbar mt-4 flex gap-2 overflow-x-auto pb-1">
              {steps.map((item, index) => {
                const active = index === currentStep;
                return (
                  <button
                    key={item.index}
                    type="button"
                    onClick={() => handleSelect(index)}
                    aria-label={`Go to step ${item.index}: ${item.title}`}
                    aria-current={active ? "step" : undefined}
                    className={`group relative w-[76px] shrink-0 overflow-hidden rounded-lg border bg-white transition sm:w-[92px] ${
                      active
                        ? "border-accent ring-2 ring-accent/25"
                        : "border-ink/10 opacity-80 hover:opacity-100"
                    }`}
                  >
                    <img
                      src={assetUrl(item.pngUrl)}
                      alt=""
                      loading="lazy"
                      draggable={false}
                      className="aspect-[4/3] w-full object-cover"
                    />
                    <span
                      className={`absolute inset-x-0 bottom-0 py-0.5 text-center text-[10px] font-semibold ${
                        active ? "bg-accent text-white" : "bg-ink/55 text-paper"
                      }`}
                    >
                      {String(item.index).padStart(2, "0")}
                    </span>
                  </button>
                );
              })}
            </div>
          </section>

          <aside className="lg:sticky lg:top-[84px] lg:self-start">
            <div className="rounded-[26px] border border-ink/10 bg-white/80 p-5 shadow-paper sm:p-6">
              <div className="flex items-center justify-between gap-3">
                <span className="min-w-0 rounded-full bg-parchment px-2.5 py-1 text-[10px] font-semibold uppercase leading-tight tracking-[0.1em] text-graphite">
                  {phase.index > 0 ? `Phase ${phase.index}/${phase.total} · ${step.phase}` : step.phase}
                </span>
                <span className="shrink-0 font-mono text-[11px] tabular-nums text-graphite/70">
                  {String(step.index).padStart(2, "0")} / {String(total).padStart(2, "0")}
                </span>
              </div>

              <h1 className="mt-3 font-display text-2xl leading-tight sm:text-[28px]">
                {step.title}
              </h1>
              <p className="mt-2 text-sm leading-relaxed text-graphite">{step.instruction}</p>

              <div className="mt-3 flex gap-1" aria-hidden="true">
                {PHASE_ORDER.map((name, index) => (
                  <span
                    key={name}
                    className={`h-1 flex-1 rounded-full transition-colors ${
                      phase.index > index ? "bg-accent" : "bg-ink/10"
                    }`}
                  />
                ))}
              </div>

              <div className="mt-4 rounded-xl border border-ink/10 bg-paper/70 px-3 py-2.5">
                <p className="text-[11px] leading-relaxed text-graphite">
                  <span className="font-semibold text-ink">Tip · </span>
                  {PHASE_TIP[step.phase] ??
                    "Follow the highlighted strokes, then try the step on paper."}
                </p>
              </div>

              <div className="mt-5 border-t border-ink/10 pt-4">
                <div className="flex items-center justify-between">
                  <label
                    htmlFor="reference-opacity"
                    className="text-[11px] font-semibold uppercase tracking-[0.14em] text-graphite"
                  >
                    Reference photo
                  </label>
                  <span className="font-mono text-[11px] text-graphite/70">
                    {photoOnly ? 100 : Math.round(overlayOpacity)}%
                  </span>
                </div>
                <input
                  id="reference-opacity"
                  type="range"
                  min={0}
                  max={100}
                  step={1}
                  value={photoOnly ? 100 : overlayOpacity}
                  disabled={photoOnly}
                  onChange={(event) => setOverlay(Number(event.target.value))}
                  className="range mt-2 w-full"
                />
                <p className="mt-1 text-[10px] text-graphite/60">
                  Slide to fade the photo under the drawing.
                </p>
              </div>

              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={toggleGrid}
                  aria-pressed={showGrid}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition ${
                    showGrid
                      ? "border-accent/30 bg-accentSoft text-accent"
                      : "border-ink/10 bg-white/70 text-graphite hover:text-ink"
                  }`}
                >
                  <Icon name="grid" className="h-3.5 w-3.5" />
                  Grid
                </button>
                <button
                  type="button"
                  onClick={togglePhotoOnly}
                  aria-pressed={photoOnly}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition ${
                    photoOnly
                      ? "border-accent/30 bg-accentSoft text-accent"
                      : "border-ink/10 bg-white/70 text-graphite hover:text-ink"
                  }`}
                >
                  <Icon name="photo" className="h-3.5 w-3.5" />
                  Photo
                </button>
                <button
                  type="button"
                  onClick={() => setPlaying(!playing)}
                  aria-pressed={playing}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition ${
                    playing
                      ? "border-ink bg-ink text-paper"
                      : "border-ink/10 bg-white/70 text-graphite hover:text-ink"
                  }`}
                >
                  <Icon name={playing ? "pause" : "play"} className="h-3.5 w-3.5" />
                  {playing ? "Pause" : "Play"}
                </button>
              </div>

              <div className="mt-4 flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setZoom(zoom - 0.25)}
                  className="flex h-8 w-8 items-center justify-center rounded-full border border-ink/10 bg-white/70 text-graphite transition hover:text-ink"
                  aria-label="Zoom out"
                >
                  <Icon name="zoom-out" className="h-4 w-4" />
                </button>
                <span className="w-12 text-center font-mono text-xs tabular-nums text-graphite">
                  {Math.round(zoom * 100)}%
                </span>
                <button
                  type="button"
                  onClick={() => setZoom(zoom + 0.25)}
                  className="flex h-8 w-8 items-center justify-center rounded-full border border-ink/10 bg-white/70 text-graphite transition hover:text-ink"
                  aria-label="Zoom in"
                >
                  <Icon name="zoom-in" className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={resetView}
                  className="ml-auto inline-flex items-center gap-1.5 rounded-full px-2.5 py-1.5 text-xs text-graphite transition hover:bg-parchment hover:text-ink"
                >
                  <Icon name="reset" className="h-3.5 w-3.5" />
                  Reset view
                </button>
              </div>

              {palette.length > 0 ? (
                <div className="mt-5 border-t border-ink/10 pt-4">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-graphite">
                    Palette
                  </p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {palette.map((color) => (
                      <span
                        key={color}
                        title={color}
                        className="h-5 w-5 rounded-full border border-ink/10"
                        style={{ backgroundColor: color }}
                      />
                    ))}
                  </div>
                </div>
              ) : null}

              <div className="mt-5 border-t border-ink/10 pt-4">
                <div className="flex items-center justify-between text-sm">
                  <button
                    type="button"
                    onClick={handlePrev}
                    disabled={currentStep === 0}
                    className="inline-flex items-center gap-1.5 rounded-full px-2 py-1.5 text-graphite transition hover:bg-parchment hover:text-ink disabled:pointer-events-none disabled:opacity-30"
                  >
                    <Icon name="arrow-left" className="h-4 w-4" />
                    Back
                  </button>
                  <button
                    type="button"
                    onClick={handleNext}
                    disabled={currentStep >= total - 1}
                    className="inline-flex items-center gap-1.5 rounded-full bg-ink px-3.5 py-2 text-xs font-semibold text-paper transition hover:bg-ink/90 disabled:pointer-events-none disabled:opacity-30"
                  >
                    Next step
                    <Icon name="arrow-right" className="h-4 w-4" />
                  </button>
                </div>
                <div className="mt-3 h-1 overflow-hidden rounded-full bg-parchment">
                  <div
                    className="h-full rounded-full bg-accent transition-[width] duration-300"
                    style={{ width: `${((currentStep + 1) / total) * 100}%` }}
                  />
                </div>
                <p className="mt-2 text-center text-[10px] text-graphite/60">
                  {currentStep + 1} of {total} steps · saved for 24 hours on this server
                </p>
              </div>
            </div>

            <p className="mt-3 px-3 text-center text-[10px] leading-relaxed text-graphite/60">
              Try each step on paper before moving on. The blue lines show what is new.
            </p>
          </aside>
        </div>
      </main>

      <nav
        aria-label="Step navigation"
        className="fixed inset-x-0 bottom-0 z-30 border-t border-ink/10 bg-paper/95 backdrop-blur lg:hidden"
      >
        <div className="safe-bottom mx-auto flex max-w-3xl items-center gap-2 px-3 py-2">
          <button
            type="button"
            onClick={handlePrev}
            disabled={currentStep === 0}
            aria-label="Previous step"
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full border border-ink/10 bg-white/80 text-ink transition active:bg-parchment disabled:pointer-events-none disabled:opacity-30"
          >
            <Icon name="chevron-left" className="h-5 w-5" />
          </button>
          <button
            type="button"
            onClick={() => stageRef.current?.scrollIntoView({ behavior: "smooth", block: "center" })}
            className="min-w-0 flex-1 rounded-lg px-1 py-1 text-center"
          >
            <span className="block truncate text-xs font-semibold text-ink">{step.title}</span>
            <span className="block truncate text-[10px] text-graphite/70">
              Step {step.index} of {total} · {step.phase}
            </span>
          </button>
          <button
            type="button"
            onClick={handleNext}
            disabled={currentStep >= total - 1}
            aria-label="Next step"
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-ink text-paper transition active:bg-ink/90 disabled:pointer-events-none disabled:opacity-30"
          >
            <Icon name="chevron-right" className="h-5 w-5" />
          </button>
        </div>
      </nav>
    </div>
  );
}
