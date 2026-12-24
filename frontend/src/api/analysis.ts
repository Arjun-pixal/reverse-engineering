import { apiClient, API_BASE_URL } from "@/api/client";
import { useAuthStore } from "@/store/authStore";
import type { AnalysisJob } from "@/types/api";

export interface FrameworkDetection {
  name: string;
  category: string;
  confidence: number;
  evidence: string[];
}

export interface ManifestComponent {
  name: string;
  type: string;
  exported: boolean | null;
  permission: string | null;
  source: string;
}

export interface AnalysisComponents {
  activities: ManifestComponent[];
  services: ManifestComponent[];
  receivers: ManifestComponent[];
  providers: ManifestComponent[];
  application_flags: Record<string, boolean | string>;
  verified: boolean;
}

export interface DependencyItem {
  name: string;
  category: string;
  version: string | null;
  confidence: number;
  evidence: string;
}

export interface ApiReferenceItem {
  url: string;
  scheme: string;
  source_file: string;
  confidence: string;
  sensitive_masked: boolean;
  note: string;
}

export interface ResourceCategory {
  name: string;
  file_count: number;
  size_bytes: number;
}

export interface ResourcesSummary {
  total_entries: number;
  total_uncompressed_bytes: number;
  indexed_entries: number;
  truncated_index: boolean;
  categories: ResourceCategory[];
  largest_files: { path: string; size_bytes: number; category: string }[];
}

export interface PermissionClassification {
  name: string;
  category: string;
  risk: string;
  purpose: string;
  usage_note: string;
}

export interface SecurityFinding {
  id: string;
  title: string;
  severity: string;
  confidence: string;
  evidence: string;
  remediation: string;
}

export interface PerformanceFinding {
  id: string;
  title: string;
  impact: string;
  evidence: string;
  recommendation: string;
  disclaimer: string;
}

export interface LagIndicator {
  id: string;
  title: string;
  severity: string;
  evidence: string;
  why_it_matters: string;
  fix_steps: string[];
}

export interface NetworkAuditItem {
  host: string;
  category: string;
  reference_count: number;
  schemes: string[];
  uses_cleartext_http: boolean;
  is_potential_unwanted_call: boolean;
  source_files: string[];
  recommendation: string;
}

export interface FixPlanItem {
  priority: string;
  area: string;
  issue: string;
  evidence: string;
  why_it_matters: string;
  fix_steps: string[];
  verify_with: string;
}

export interface DeepDiagnostics {
  static_pressure_level: string;
  disclaimer: string;
  summary: {
    lag_indicators_count: number;
    unwanted_or_third_party_hosts: number;
    total_unique_hosts: number;
    app_holes_count: number;
    heavy_startup_sdks_count: number;
    heavy_startup_sdks: string[];
  };
  lag_indicators: LagIndicator[];
  network_audit: NetworkAuditItem[];
  fix_plan: FixPlanItem[];
}

export interface AnalysisResult {
  id: string;
  project_id: string;
  artifact_id: string;
  job_id: string | null;
  frameworks: FrameworkDetection[];
  components: AnalysisComponents;
  dependencies: DependencyItem[];
  api_references: ApiReferenceItem[];
  resources_summary: ResourcesSummary;
  permission_analysis: PermissionClassification[];
  security_findings: SecurityFinding[];
  performance_findings: PerformanceFinding[];
  diagnostics?: DeepDiagnostics | null;
  tools_used: Record<string, boolean>;
  limitations: string[];
  created_at: string;
}

export interface ArchiveFileEntry {
  path: string;
  size_bytes: number;
  compressed_bytes: number;
  category: string;
  origin: string;
}

export interface ArchiveFileContent {
  path: string;
  size_bytes: number;
  origin: string;
  language: string;
  content: string;
  truncated: boolean;
  note: string;
}

export interface AiProviderInfo {
  id: string;
  name: string;
  configured: boolean;
  external: boolean;
  description: string;
}

export interface AiChatResponse {
  provider: string;
  answer: string;
  citations: { source: string; snippet: string }[];
  limitations: string[];
}

export async function startAnalysisJob(projectId: string): Promise<AnalysisJob> {
  const { data } = await apiClient.post<AnalysisJob>(`/jobs/projects/${projectId}/analyze`);
  return data;
}

export async function getJobStatus(jobId: string): Promise<AnalysisJob> {
  const { data } = await apiClient.get<AnalysisJob>(`/jobs/${jobId}`);
  return data;
}

export async function cancelAnalysisJob(jobId: string): Promise<AnalysisJob> {
  const { data } = await apiClient.post<AnalysisJob>(`/jobs/${jobId}/cancel`);
  return data;
}

export function openJobEventsStream(jobId: string): EventSource {
  const token = useAuthStore.getState().token ?? "";
  const url = `${API_BASE_URL}/jobs/${jobId}/events?token=${encodeURIComponent(token)}`;
  return new EventSource(url);
}

export async function getLatestAnalysis(projectId: string): Promise<AnalysisResult> {
  const { data } = await apiClient.get<AnalysisResult>(`/projects/${projectId}/analysis/latest`);
  return data;
}

export async function listArchiveFiles(
  projectId: string,
  search = ""
): Promise<{ files: ArchiveFileEntry[]; truncated: boolean; tools_used: Record<string, boolean> }> {
  const { data } = await apiClient.get(`/projects/${projectId}/files`, {
    params: { search },
  });
  return data;
}

export async function getArchiveFileContent(
  projectId: string,
  path: string
): Promise<ArchiveFileContent> {
  const { data } = await apiClient.get<ArchiveFileContent>(
    `/projects/${projectId}/files/content`,
    { params: { path } }
  );
  return data;
}

export async function listAiProviders(projectId: string): Promise<{
  external_ai_consent: boolean;
  providers: AiProviderInfo[];
}> {
  const { data } = await apiClient.get(`/projects/${projectId}/assistant/providers`);
  return data;
}

export async function sendAssistantMessage(
  projectId: string,
  provider: string,
  question: string
): Promise<AiChatResponse> {
  const { data } = await apiClient.post<AiChatResponse>(
    `/projects/${projectId}/assistant/chat`,
    { provider, question }
  );
  return data;
}

export async function downloadReport(
  projectId: string,
  format: "json" | "pdf" | "fix-plan"
): Promise<void> {
  const response = await apiClient.get<Blob>(`/projects/${projectId}/reports/${format}`, {
    responseType: "blob",
  });
  const blobUrl = URL.createObjectURL(response.data);
  const link = document.createElement("a");
  link.href = blobUrl;
  const ext = format === "pdf" ? "pdf" : "json";
  link.download = `reverse-ai-studio-${format === "fix-plan" ? "fix-plan-" : ""}${projectId.slice(0, 8)}.${ext}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(blobUrl);
}
