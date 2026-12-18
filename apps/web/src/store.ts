import { create } from "zustand";

import * as api from "./api";
import type {
  HistoryItem,
  Project,
  ProjectOptions,
  Step,
  StepsPayload,
  SubjectType,
} from "./types";

type Screen = "home" | "processing" | "viewer";

const OPTIONS_KEY = "sketchhelper.options.v1";
const HISTORY_KEY = "sketchhelper.history.v1";
const HISTORY_LIMIT = 12;

const defaultOptions: ProjectOptions = {
  subjectType: "auto",
  stepCount: 10,
  style: "pencil",
  includeColour: true,
};

function readOptions(): ProjectOptions {
  try {
    const raw = localStorage.getItem(OPTIONS_KEY);
    if (raw) return { ...defaultOptions, ...JSON.parse(raw) } as ProjectOptions;
  } catch {
    // storage may be unavailable
  }
  return defaultOptions;
}

function readHistory(): HistoryItem[] {
  try {
    const raw = localStorage.getItem(HISTORY_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as HistoryItem[]).slice(0, HISTORY_LIMIT) : [];
  } catch {
    return [];
  }
}

function writeHistory(items: HistoryItem[]): void {
  try {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(items));
  } catch {
    // ignore quota / privacy errors
  }
}

function message(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// Incremented whenever a poll loop should stop (new project, back home, etc.).
let pollToken = 0;
// Whether this page session pushed its one in-app history entry. A reload
// resets the flag, so a new flow always gets a fresh back target.
let historyEntryPushed = false;

interface AppStore {
  screen: Screen;
  project: Project | null;
  steps: Step[] | null;
  stepsPayload: StepsPayload | null;
  options: ProjectOptions;
  file: File | null;
  previewUrl: string | null;
  history: HistoryItem[];
  uploading: boolean;
  error: string | null;

  currentStep: number;
  overlayOpacity: number;
  showGrid: boolean;
  photoOnly: boolean;
  playing: boolean;
  zoom: number;
  pan: { x: number; y: number };

  setOptions: (patch: Partial<ProjectOptions>) => void;
  chooseFile: (file: File) => void;
  clearFile: () => void;
  startProject: () => Promise<void>;
  openHistory: (projectId: string) => Promise<void>;
  goHome: () => void;
  resetHome: () => void;
  removeHistory: (projectId: string) => void;

  setStep: (index: number) => void;
  nextStep: () => void;
  prevStep: () => void;
  setOverlay: (value: number) => void;
  toggleGrid: () => void;
  togglePhotoOnly: () => void;
  setPlaying: (value: boolean) => void;
  setZoom: (value: number) => void;
  panBy: (dx: number, dy: number) => void;
  resetView: () => void;
}

export const useAppStore = create<AppStore>((set, get) => {
  const addHistory = (project: Project, steps: Step[]) => {
    if (!steps.length) return;
    const item: HistoryItem = {
      id: project.id,
      createdAt: project.createdAt,
      subjectType: (project.subjectType ?? "auto") as SubjectType,
      style: project.style,
      thumbnail: steps[steps.length - 1].pngUrl,
      stepCount: steps.length,
    };
    const items = [item, ...get().history.filter((entry) => entry.id !== project.id)].slice(
      0,
      HISTORY_LIMIT,
    );
    writeHistory(items);
    set({ history: items });
  };

  // Android back should leave the viewer/processing screens instead of closing
  // the installed app. One in-app history entry is enough for the whole flow.
  const enterScreen = (screen: "processing" | "viewer") => {
    if (typeof window !== "undefined" && !historyEntryPushed) {
      window.history.pushState({ sketchhelper: true }, "");
      historyEntryPushed = true;
    }
    set({ screen });
  };

  const pollProject = async (projectId: string) => {
    const token = ++pollToken;
    while (token === pollToken) {
      try {
        const project = await api.fetchProject(projectId);
        if (token !== pollToken) return;
        set({ project });
        if (project.status === "done") {
          const payload = await api.fetchSteps(projectId);
          if (token !== pollToken) return;
          set({
            steps: payload.steps,
            stepsPayload: payload,
            project: { ...project, steps: payload.steps, palette: payload.palette },
            currentStep: 0,
            uploading: false,
            playing: false,
            error: null,
          });
          addHistory({ ...project, palette: payload.palette }, payload.steps);
          enterScreen("viewer");
          return;
        }
        if (project.status === "error") {
          set({
            error: project.error ?? "We could not draw this photo. Try another one.",
            uploading: false,
          });
          return;
        }
      } catch (error) {
        if (token !== pollToken) return;
        set({ error: message(error), uploading: false });
        return;
      }
      await sleep(900);
    }
  };

  return {
    screen: "home",
    project: null,
    steps: null,
    stepsPayload: null,
    options: readOptions(),
    file: null,
    previewUrl: null,
    history: readHistory(),
    uploading: false,
    error: null,

    currentStep: 0,
    overlayOpacity: 30,
    showGrid: false,
    photoOnly: false,
    playing: false,
    zoom: 1,
    pan: { x: 0, y: 0 },

    setOptions: (patch) => {
      const options = { ...get().options, ...patch };
      set({ options });
      try {
        localStorage.setItem(OPTIONS_KEY, JSON.stringify(options));
      } catch {
        // ignore
      }
    },

    chooseFile: (file) => {
      const previous = get().previewUrl;
      if (previous?.startsWith("blob:")) URL.revokeObjectURL(previous);
      set({
        file,
        previewUrl: URL.createObjectURL(file),
        error: null,
      });
    },

    clearFile: () => {
      const previous = get().previewUrl;
      if (previous?.startsWith("blob:")) URL.revokeObjectURL(previous);
      set({ file: null, previewUrl: null });
    },

    startProject: async () => {
      const { file, options } = get();
      if (!file) return;
      set({ uploading: true, error: null });
      try {
        const project = await api.createProject(file, options);
        set({ project, uploading: false });
        enterScreen("processing");
        await pollProject(project.id);
      } catch (error) {
        set({ uploading: false, error: message(error) });
      }
    },

    openHistory: async (projectId: string) => {
      pollToken += 1;
      set({
        uploading: true,
        error: null,
        project: null,
        steps: null,
        stepsPayload: null,
        currentStep: 0,
      });
      enterScreen("processing");
      try {
        const project = await api.fetchProject(projectId);
        set({ project, uploading: false });
        await pollProject(projectId);
      } catch (error) {
        get().resetHome();
        set({ error: message(error) });
      }
    },

    goHome: () => {
      if (typeof window !== "undefined" && historyEntryPushed) {
        historyEntryPushed = false;
        window.history.back();
        return;
      }
      get().resetHome();
    },

    resetHome: () => {
      historyEntryPushed = false;
      pollToken += 1;
      const previous = get().previewUrl;
      if (previous?.startsWith("blob:")) URL.revokeObjectURL(previous);
      set({
        screen: "home",
        project: null,
        steps: null,
        stepsPayload: null,
        file: null,
        previewUrl: null,
        uploading: false,
        error: null,
        currentStep: 0,
        overlayOpacity: 30,
        showGrid: false,
        photoOnly: false,
        playing: false,
        zoom: 1,
        pan: { x: 0, y: 0 },
      });
    },

    removeHistory: (projectId) => {
      const items = get().history.filter((item) => item.id !== projectId);
      writeHistory(items);
      set({ history: items });
    },

    setStep: (index) => {
      const steps = get().steps;
      if (!steps?.length) return;
      set({
        currentStep: Math.min(Math.max(index, 0), steps.length - 1),
        photoOnly: false,
      });
    },

    nextStep: () => {
      const { currentStep, steps } = get();
      if (steps) set({ currentStep: Math.min(currentStep + 1, steps.length - 1), photoOnly: false });
    },

    prevStep: () => {
      const { currentStep } = get();
      set({ currentStep: Math.max(currentStep - 1, 0), photoOnly: false });
    },

    setOverlay: (value) => set({ overlayOpacity: Math.min(100, Math.max(0, value)) }),
    toggleGrid: () => set({ showGrid: !get().showGrid }),
    togglePhotoOnly: () => set({ photoOnly: !get().photoOnly }),
    setPlaying: (value) => {
      const steps = get().steps;
      if (!steps) return;
      if (value && get().currentStep >= steps.length - 1) {
        set({ currentStep: 0, playing: true, photoOnly: false });
        return;
      }
      set({ playing: value, photoOnly: false });
    },
    setZoom: (value) => set({ zoom: Math.min(6, Math.max(0.5, value)) }),
    panBy: (dx, dy) => {
      const pan = get().pan;
      set({ pan: { x: pan.x + dx, y: pan.y + dy } });
    },
    resetView: () => set({ zoom: 1, pan: { x: 0, y: 0 } }),
  };
});
