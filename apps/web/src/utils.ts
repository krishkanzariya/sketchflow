export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function formatDate(iso: string): string {
  try {
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return "";
    return new Intl.DateTimeFormat(undefined, {
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    }).format(date);
  } catch {
    return "";
  }
}

export function subjectLabel(subject?: string | null): string {
  switch (subject) {
    case "person":
      return "Person";
    case "animal":
      return "Animal";
    case "place":
      return "Place";
    default:
      return "Auto detected";
  }
}

export function stepBadge(index: number, total: number): string {
  return `Step ${String(index).padStart(2, "0")} of ${String(total).padStart(2, "0")}`;
}

export const PHASE_ORDER = [
  "Frame & focal point",
  "Primary masses",
  "Secondary shapes",
  "Refine edges & line weight",
  "Texture, value & detail",
] as const;

export function phaseProgress(phase?: string | null): { index: number; total: number } {
  const found = PHASE_ORDER.findIndex((item) => item === phase);
  return { index: found >= 0 ? found + 1 : 0, total: PHASE_ORDER.length };
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

interface Point {
  x: number;
  y: number;
}

export function pointerDistance(a: Point, b: Point): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}
