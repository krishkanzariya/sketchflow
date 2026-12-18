import type {
  ExportFormat,
  Project,
  ProjectOptions,
  StepsPayload,
} from "./types";

const configuredBase = (import.meta.env.VITE_API_BASE as string | undefined)?.trim();
export const API_BASE = (configuredBase ?? "").replace(/\/$/, "");

/** Resolve a server-relative artwork URL (e.g. /files/...) against the API base. */
export function assetUrl(path: string | undefined | null): string {
  if (!path) return "";
  if (/^https?:\/\//.test(path) || path.startsWith("data:") || path.startsWith("blob:")) {
    return path;
  }
  return `${API_BASE}${path}`;
}

async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail)) {
      return body.detail.map((item: { msg?: string }) => item.msg ?? "Invalid value").join(", ");
    }
    if (body?.detail?.message) return body.detail.message;
  } catch {
    // not JSON; fall through
  }
  return `Request failed (${response.status})`;
}

export async function createProject(file: File, options: ProjectOptions): Promise<Project> {
  const form = new FormData();
  form.append("file", file);
  form.append("subject_type", options.subjectType);
  form.append("step_count", String(options.stepCount));
  form.append("style", options.style);
  form.append("include_colour", String(options.includeColour));

  const response = await fetch(`${API_BASE}/api/projects`, { method: "POST", body: form });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

export async function fetchProject(projectId: string): Promise<Project> {
  const response = await fetch(`${API_BASE}/api/projects/${projectId}`);
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

export async function fetchSteps(projectId: string): Promise<StepsPayload> {
  const response = await fetch(`${API_BASE}/api/projects/${projectId}/steps`);
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

export async function fetchProjects(): Promise<Project[]> {
  const response = await fetch(`${API_BASE}/api/projects`);
  if (!response.ok) throw new Error(await readError(response));
  const body = await response.json();
  return body.projects ?? [];
}

export async function deleteProject(projectId: string): Promise<void> {
  const response = await fetch(`${API_BASE}/api/projects/${projectId}`, { method: "DELETE" });
  if (!response.ok && response.status !== 404) throw new Error(await readError(response));
}

export function exportUrl(projectId: string, format: ExportFormat): string {
  return `${API_BASE}/api/projects/${projectId}/export?format=${format}`;
}
