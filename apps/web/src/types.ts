export type SubjectType = "auto" | "person" | "animal" | "place";
export type Style = "pencil" | "ink";
export type StepCount = 6 | 10 | 14;
export type ProjectStatus = "queued" | "processing" | "done" | "error";
export type StepKind = "reference" | "construction" | "lineart" | "tone" | "colour";
export type ExportFormat = "pdf" | "zip" | "gif";

export interface ProjectOptions {
  subjectType: SubjectType;
  stepCount: StepCount;
  style: Style;
  includeColour: boolean;
}

export interface Progress {
  stage: string;
  percent: number;
  label?: string;
}

export interface Step {
  index: number;
  stage: string;
  phase: string;
  kind: StepKind;
  title: string;
  instruction: string;
  svgUrl: string;
  pngUrl: string;
  newStrokeIds: string[];
  strokeCount: number;
  newStrokeCount: number;
  fillCount: number;
}

export interface Project {
  id: string;
  status: ProjectStatus;
  requestedSubjectType?: SubjectType;
  subjectType?: SubjectType | null;
  style: Style;
  includeColour: boolean;
  stepCount: number;
  createdAt: string;
  updatedAt: string;
  progress: Progress;
  steps: Step[];
  palette?: string[];
  photoUrl: string;
  width?: number;
  height?: number;
  error?: string | null;
}

export interface StepsPayload {
  projectId: string;
  subjectType: SubjectType;
  style: Style;
  includeColour: boolean;
  stepCount: number;
  palette: string[];
  photoUrl: string;
  width: number;
  height: number;
  steps: Step[];
}

export interface HistoryItem {
  id: string;
  createdAt: string;
  subjectType: SubjectType;
  style: Style;
  thumbnail: string;
  stepCount: number;
}
