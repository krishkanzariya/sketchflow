import { describe, expect, it } from "vitest";

import { API_BASE, assetUrl } from "./api";
import {
  clamp,
  formatFileSize,
  phaseProgress,
  pointerDistance,
  stepBadge,
  subjectLabel,
} from "./utils";

describe("clamp", () => {
  it("keeps values inside the range", () => {
    expect(clamp(0.5, 0, 1)).toBe(0.5);
    expect(clamp(-4, 0, 1)).toBe(0);
    expect(clamp(12, 0, 1)).toBe(1);
  });
});

describe("formatFileSize", () => {
  it("uses kilobytes below 1 MB", () => {
    expect(formatFileSize(2048)).toBe("2 KB");
    expect(formatFileSize(12)).toBe("1 KB");
  });

  it("uses megabytes from 1 MB", () => {
    expect(formatFileSize(3 * 1024 * 1024)).toBe("3.0 MB");
  });
});

describe("labels", () => {
  it("labels every subject type", () => {
    expect(subjectLabel("person")).toBe("Person");
    expect(subjectLabel("animal")).toBe("Animal");
    expect(subjectLabel("place")).toBe("Place");
    expect(subjectLabel("auto")).toBe("Auto detected");
    expect(subjectLabel(null)).toBe("Auto detected");
  });

  it("pads step counters", () => {
    expect(stepBadge(3, 10)).toBe("Step 03 of 10");
  });

  it("counts the five artist passes", () => {
    expect(phaseProgress("Frame & focal point")).toEqual({ index: 1, total: 5 });
    expect(phaseProgress("Texture, value & detail")).toEqual({ index: 5, total: 5 });
    expect(phaseProgress("unknown")).toEqual({ index: 0, total: 5 });
    expect(phaseProgress(null)).toEqual({ index: 0, total: 5 });
  });
});

describe("pointerDistance", () => {
  it("measures Euclidean distance", () => {
    expect(pointerDistance({ x: 0, y: 0 }, { x: 3, y: 4 })).toBe(5);
  });
});

describe("assetUrl", () => {
  it("resolves server-relative artwork against the API base", () => {
    expect(assetUrl("/files/id/step.png")).toBe(`${API_BASE}/files/id/step.png`);
  });

  it("leaves absolute and empty URLs alone", () => {
    expect(assetUrl("https://example.com/a.png")).toBe("https://example.com/a.png");
    expect(assetUrl("data:image/png;base64,abc")).toBe("data:image/png;base64,abc");
    expect(assetUrl(undefined)).toBe("");
  });
});
