import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Cpu,
  FileArchive,
  Fingerprint,
  Hash,
  Info,
  KeyRound,
  Package,
  Play,
  ShieldCheck,
  Smartphone,
  Square,
} from "lucide-react";
import { cancelAnalysisJob, openJobEventsStream, startAnalysisJob } from "@/api/analysis";
import { fetchIconBlobUrl, getProject } from "@/api/projects";
import { extractErrorMessage } from "@/api/client";
import { ApkDropzone } from "@/components/upload/ApkDropzone";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatBytes, formatDate } from "@/lib/utils";

function AppIconPreview({ iconUrl, alt }: { iconUrl: string | null; alt: string }) {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    let created: string | null = null;
    if (!iconUrl) {
      setBlobUrl(null);
      return;
    }
    fetchIconBlobUrl(iconUrl)
      .then((url) => {
        if (active) {
          created = url;
          setBlobUrl(url);
        } else {
          URL.revokeObjectURL(url);
        }
      })
      .catch(() => {
        if (active) setBlobUrl(null);
      });
    return () => {
      active = false;
      if (created) URL.revokeObjectURL(created);
    };
  }, [iconUrl]);

  if (!blobUrl) {
    return (
      <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl border border-border bg-muted text-muted-foreground">
        <Smartphone className="h-7 w-7" />
      </div>
    );
  }
  return (
    <img
      src={blobUrl}
      alt={alt}
      className="h-14 w-14 shrink-0 rounded-xl border border-border bg-background object-contain p-1"
    />
  );
}

function MetaItem({ label, value, mono = false }: { label: string; value: string | null | undefined; mono?: boolean }) {
  return (
    <div className="rounded-md border border-border bg-muted/25 p-3">
      <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
      <p
        className={`mt-1 break-all text-sm font-medium ${mono ? "font-mono text-xs" : ""} ${
          value ? "text-foreground" : "italic text-muted-foreground"
        }`}
      >
        {value || "Unavailable"}
      </p>
    </div>
  );
}

export function ProjectOverviewPage() {
  const { projectId = "" } = useParams();
  const queryClient = useQueryClient();
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [jobStage, setJobStage] = useState<string | null>(null);
  const [jobProgress, setJobProgress] = useState<number>(0);
  const [jobStatus, setJobStatus] = useState<string | null>(null);
  const [jobError, setJobError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeJobId) return;
    const es = openJobEventsStream(activeJobId);
    es.addEventListener("progress", (evt) => {
      try {
        const data = JSON.parse((evt as MessageEvent<string>).data);
        setJobStage(data.current_stage);
        setJobProgress(data.progress_percent ?? 0);
        setJobStatus(data.status);
      } catch {
        // Ignore malformed SSE frames
      }
    });
    es.addEventListener("done", (evt) => {
      try {
        const data = JSON.parse((evt as MessageEvent<string>).data);
        setJobStage(data.current_stage);
        setJobProgress(data.progress_percent ?? 100);
        setJobStatus(data.status);
        if (data.error_message) setJobError(data.error_message);
      } catch {
        // Ignore malformed SSE frames
      }
      es.close();
      setActiveJobId(null);
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["analysis-latest", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["analysis-files", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
    });
    es.onerror = () => {
      es.close();
      setActiveJobId(null);
    };
    return () => {
      es.close();
    };
  }, [activeJobId, projectId, queryClient]);

  async function handleRunAnalysis() {
    setJobError(null);
    try {
      const job = await startAnalysisJob(projectId);
      setActiveJobId(job.id);
      setJobStatus(job.status);
      setJobStage(job.current_stage);
      setJobProgress(job.progress_percent);
    } catch (err) {
      setJobError(extractErrorMessage(err));
    }
  }

  async function handleCancelAnalysis() {
    if (!activeJobId) return;
    try {
      await cancelAnalysisJob(activeJobId);
      setActiveJobId(null);
      setJobStatus("cancelled");
    } catch (err) {
      setJobError(extractErrorMessage(err));
    }
  }

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => getProject(projectId),
    enabled: Boolean(projectId),
  });

  if (projectQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-44 w-full" />
        <div className="grid gap-4 md:grid-cols-3">
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
        </div>
      </div>
    );
  }

  if (projectQuery.isError || !projectQuery.data) {
    return (
      <div className="space-y-4">
        <Link to="/projects">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="h-4 w-4" />
            Back to Projects
          </Button>
        </Link>
        <Alert variant="destructive">
          {extractErrorMessage(projectQuery.error)}
        </Alert>
      </div>
    );
  }

  const project = projectQuery.data;
  const latest = project.artifacts[0] ?? null;
  const meta = project.latest_metadata;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-4">
          <AppIconPreview
            iconUrl={meta?.icon_url ?? null}
            alt={meta?.app_name || project.name}
          />
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-semibold tracking-tight">{project.name}</h1>
              <Badge variant={project.status === "uploaded" ? "success" : "secondary"}>
                {project.status}
              </Badge>
              {latest?.is_duplicate && (
                <Badge variant="warning">Duplicate SHA-256</Badge>
              )}
            </div>
            {project.description && (
              <p className="mt-1 text-sm text-muted-foreground">{project.description}</p>
            )}
            {meta?.package_name && (
              <p className="mt-1 font-mono text-xs text-primary">{meta.package_name}</p>
            )}
          </div>
        </div>
        <Link to="/projects">
          <Button variant="outline" size="sm">
            <ArrowLeft className="h-4 w-4" />
            All Projects
          </Button>
        </Link>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <FileArchive className="h-4 w-4 text-primary" />
            Upload APK Artifact
          </CardTitle>
          <CardDescription>
            Upload a new APK build to validate archive safety, calculate SHA-256, detect duplicates, and extract real metadata.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ApkDropzone
            projectId={project.id}
            onUploaded={() => {
              void queryClient.invalidateQueries({ queryKey: ["project", project.id] });
              void queryClient.invalidateQueries({ queryKey: ["projects"] });
            }}
          />
        </CardContent>
      </Card>

      {latest && meta ? (
        <>
          <Card>
            <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-4">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <Cpu className="h-4 w-4 text-primary" />
                  Deep Static Analysis Pipeline (Phases 3–6)
                </CardTitle>
                <CardDescription>
                  Runs sequential stages: archive inventory, framework detection, manifest architecture, permissions & dependencies, API URL scan, defensive security & static performance indicators.
                </CardDescription>
              </div>
              <div className="flex items-center gap-2">
                {activeJobId ? (
                  <Button variant="destructive" size="sm" onClick={() => void handleCancelAnalysis()}>
                    <Square className="h-3.5 w-3.5" />
                    Cancel Job
                  </Button>
                ) : (
                  <Button size="sm" onClick={() => void handleRunAnalysis()}>
                    <Play className="h-3.5 w-3.5" />
                    Run Full Static Analysis
                  </Button>
                )}
              </div>
            </CardHeader>
            {(activeJobId || jobStatus || jobError) && (
              <CardContent className="space-y-2 pt-0">
                {jobError && <Alert variant="destructive" className="text-xs">{jobError}</Alert>}
                {jobStatus && (
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-muted-foreground">
                        Status: <strong className="text-foreground">{jobStatus}</strong>
                        {jobStage ? ` • Stage: ${jobStage}` : ""}
                      </span>
                      <span className="font-mono">{jobProgress}%</span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-secondary">
                      <div
                        className="h-full bg-primary transition-all duration-300"
                        style={{ width: `${jobProgress}%` }}
                      />
                    </div>
                  </div>
                )}
              </CardContent>
            )}
          </Card>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardContent className="p-4">
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <Package className="h-3.5 w-3.5" />
                  <span>Version</span>
                </div>
                <p className="mt-1.5 text-lg font-semibold">
                  {meta.version_name || "N/A"}
                </p>
                <p className="text-xs text-muted-foreground">
                  Code: {meta.version_code || "Unavailable"}
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-4">
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <Smartphone className="h-3.5 w-3.5" />
                  <span>SDK Levels</span>
                </div>
                <p className="mt-1.5 text-lg font-semibold">
                  API {meta.min_sdk || "?"} → {meta.target_sdk || "?"}
                </p>
                <p className="text-xs text-muted-foreground">
                  Min SDK / Target SDK
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-4">
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <Hash className="h-3.5 w-3.5" />
                  <span>Archive Size</span>
                </div>
                <p className="mt-1.5 text-lg font-semibold">
                  {formatBytes(latest.file_size_bytes)}
                </p>
                <p className="text-xs text-muted-foreground">
                  {latest.entry_count.toLocaleString()} entries • {latest.compression_ratio}x ratio
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="p-4">
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <KeyRound className="h-3.5 w-3.5" />
                  <span>Permissions</span>
                </div>
                <p className="mt-1.5 text-lg font-semibold">
                  {meta.declared_permissions.length}
                </p>
                <Link
                  to={`/projects/${project.id}/permissions`}
                  className="text-xs text-primary hover:underline"
                >
                  Inspect declared permissions →
                </Link>
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Info className="h-4 w-4 text-primary" />
                  Application Metadata
                </CardTitle>
                <CardDescription>
                  Extracted via <span className="font-mono">{meta.extraction_engine}</span>
                </CardDescription>
              </CardHeader>
              <CardContent className="grid gap-3 sm:grid-cols-2">
                <MetaItem label="Application Name" value={meta.app_name} />
                <MetaItem label="Package Name" value={meta.package_name} mono />
                <MetaItem label="Version Name" value={meta.version_name} />
                <MetaItem label="Version Code" value={meta.version_code} />
                <MetaItem label="Minimum SDK" value={meta.min_sdk} />
                <MetaItem label="Target SDK" value={meta.target_sdk} />
                <MetaItem label="DEX Files" value={`${meta.dex_count} (${meta.has_dex ? "present" : "none"})`} />
                <MetaItem
                  label="Native ABIs"
                  value={meta.native_abis.length > 0 ? meta.native_abis.join(", ") : "None detected"}
                />
                <div className="sm:col-span-2">
                  <MetaItem label="SHA-256 Digest" value={latest.sha256} mono />
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-primary" />
                  Signing Metadata
                </CardTitle>
                <CardDescription>
                  Static signature container inspection (no code execution).
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex items-center gap-2">
                  {meta.signing_info.present ? (
                    <Badge variant="success" className="gap-1">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Signature container detected
                    </Badge>
                  ) : (
                    <Badge variant="warning" className="gap-1">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      No signature container detected
                    </Badge>
                  )}
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <MetaItem
                    label="Signature Schemes"
                    value={
                      meta.signing_info.signature_schemes?.length
                        ? meta.signing_info.signature_schemes.join(", ")
                        : null
                    }
                  />
                  <MetaItem
                    label="Certificate Files"
                    value={
                      meta.signing_info.certificate_files?.length
                        ? meta.signing_info.certificate_files.join(", ")
                        : null
                    }
                    mono
                  />
                  <MetaItem label="Subject" value={meta.signing_info.subject} />
                  <MetaItem label="Issuer" value={meta.signing_info.issuer} />
                  <div className="sm:col-span-2">
                    <MetaItem
                      label="Certificate SHA-256 Fingerprint"
                      value={meta.signing_info.sha256_fingerprint}
                      mono
                    />
                  </div>
                </div>

                {meta.signing_info.notes?.length > 0 && (
                  <Alert variant="info" className="text-xs">
                    {meta.signing_info.notes.join(" ")}
                  </Alert>
                )}
              </CardContent>
            </Card>
          </div>

          {meta.extraction_limitations.length > 0 && (
            <Alert variant="warning" className="space-y-1.5">
              <div className="flex items-center gap-2 font-medium">
                <AlertTriangle className="h-4 w-4 text-amber-500" />
                <span>Extraction Limitations (Honest Static Report)</span>
              </div>
              <ul className="list-disc space-y-1 pl-6 text-xs text-muted-foreground">
                {meta.extraction_limitations.map((note, idx) => (
                  <li key={idx}>{note}</li>
                ))}
              </ul>
            </Alert>
          )}

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Fingerprint className="h-4 w-4 text-primary" />
                Upload History ({project.artifacts.length})
              </CardTitle>
              <CardDescription>
                Immutable record of validated APK artifacts uploaded to this project.
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-muted-foreground">
                    <th className="pb-2 pr-4 font-medium">Filename</th>
                    <th className="pb-2 pr-4 font-medium">SHA-256</th>
                    <th className="pb-2 pr-4 font-medium">Size</th>
                    <th className="pb-2 pr-4 font-medium">Entries</th>
                    <th className="pb-2 pr-4 font-medium">Duplicate</th>
                    <th className="pb-2 font-medium">Uploaded</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {project.artifacts.map((art) => (
                    <tr key={art.id}>
                      <td className="py-2.5 pr-4 font-medium">{art.original_filename}</td>
                      <td className="py-2.5 pr-4 font-mono text-muted-foreground">
                        {art.sha256.slice(0, 16)}…
                      </td>
                      <td className="py-2.5 pr-4">{formatBytes(art.file_size_bytes)}</td>
                      <td className="py-2.5 pr-4">{art.entry_count.toLocaleString()}</td>
                      <td className="py-2.5 pr-4">
                        {art.is_duplicate ? (
                          <Badge variant="warning">Duplicate</Badge>
                        ) : (
                          <Badge variant="outline">Unique</Badge>
                        )}
                      </td>
                      <td className="py-2.5 text-muted-foreground">{formatDate(art.uploaded_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </>
      ) : (
        <Card className="p-10 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-muted text-muted-foreground">
            <Cpu className="h-6 w-6" />
          </div>
          <h3 className="text-base font-medium">Waiting for first APK upload</h3>
          <p className="mt-1 text-sm text-muted-foreground">
            Once uploaded, real extracted metadata, icon, signing container details, and declared permissions will appear here.
          </p>
        </Card>
      )}
    </div>
  );
}
