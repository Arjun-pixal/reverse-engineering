import { apiClient } from "@/api/client";
import type { ApkArtifact, ProjectDetail, ProjectSummary } from "@/types/api";

export async function listProjects(): Promise<ProjectSummary[]> {
  const { data } = await apiClient.get<ProjectSummary[]>("/projects");
  return data;
}

export async function createProject(payload: {
  name: string;
  description?: string;
}): Promise<ProjectSummary> {
  const { data } = await apiClient.post<ProjectSummary>("/projects", payload);
  return data;
}

export async function getProject(projectId: string): Promise<ProjectDetail> {
  const { data } = await apiClient.get<ProjectDetail>(`/projects/${projectId}`);
  return data;
}

export async function deleteProject(projectId: string): Promise<void> {
  await apiClient.delete(`/projects/${projectId}`);
}

export async function updateAiConsent(
  projectId: string,
  external_ai_consent: boolean
): Promise<ProjectSummary> {
  const { data } = await apiClient.patch<ProjectSummary>(
    `/projects/${projectId}/consent`,
    { external_ai_consent }
  );
  return data;
}

export async function uploadApkFile(
  projectId: string,
  file: File,
  onProgress?: (percent: number) => void
): Promise<ApkArtifact> {
  const formData = new FormData();
  formData.append("file", file);
  const { data } = await apiClient.post<ApkArtifact>(
    `/projects/${projectId}/upload`,
    formData,
    {
      headers: { "Content-Type": "multipart/form-data" },
      onUploadProgress: (event) => {
        if (event.total && onProgress) {
          onProgress(Math.round((event.loaded * 100) / event.total));
        }
      },
    }
  );
  return data;
}

export async function fetchIconBlobUrl(iconPath: string): Promise<string> {
  // iconPath comes from backend as /api/v1/projects/.../icon
  const relative = iconPath.replace(/^\/api\/v1/, "");
  const response = await apiClient.get<Blob>(relative, { responseType: "blob" });
  return URL.createObjectURL(response.data);
}
