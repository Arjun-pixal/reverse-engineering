export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface SigningInfo {
  present: boolean;
  signature_schemes: string[];
  certificate_files: string[];
  subject: string | null;
  issuer: string | null;
  serial_number: string | null;
  sha256_fingerprint: string | null;
  valid_from: string | null;
  valid_until: string | null;
  notes: string[];
}

export interface ApkMetadata {
  id: string;
  artifact_id: string;
  app_name: string | null;
  package_name: string | null;
  version_name: string | null;
  version_code: string | null;
  min_sdk: string | null;
  target_sdk: string | null;
  compile_sdk: string | null;
  has_icon: boolean;
  icon_url: string | null;
  icon_content_type: string | null;
  has_manifest: boolean;
  has_dex: boolean;
  dex_count: number;
  native_abis: string[];
  declared_permissions: string[];
  signing_info: SigningInfo;
  extraction_engine: string;
  extraction_limitations: string[];
  extracted_at: string;
}

export interface ApkArtifact {
  id: string;
  project_id: string;
  original_filename: string;
  sha256: string;
  file_size_bytes: number;
  entry_count: number;
  uncompressed_size_bytes: number;
  compression_ratio: number;
  is_duplicate: boolean;
  duplicate_of_artifact_id: string | null;
  uploaded_at: string;
  metadata: ApkMetadata | null;
}

export interface AnalysisJob {
  id: string;
  project_id: string;
  artifact_id: string;
  status: string;
  current_stage: string | null;
  progress_percent: number;
  stage_results: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface ProjectSummary {
  id: string;
  name: string;
  description: string | null;
  status: string;
  external_ai_consent: boolean;
  artifact_count: number;
  latest_artifact: ApkArtifact | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectDetail {
  id: string;
  name: string;
  description: string | null;
  status: string;
  external_ai_consent: boolean;
  created_at: string;
  updated_at: string;
  artifacts: ApkArtifact[];
  latest_metadata: ApkMetadata | null;
  analysis_jobs: AnalysisJob[];
}

export interface ApiErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
  detail?: string;
}
