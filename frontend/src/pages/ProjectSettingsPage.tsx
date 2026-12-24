import { useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldAlert, Trash2 } from "lucide-react";
import { deleteProject, getProject, updateAiConsent } from "@/api/projects";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

export function ProjectSettingsPage() {
  const { projectId = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => getProject(projectId),
    enabled: Boolean(projectId),
  });

  const consentMutation = useMutation({
    mutationFn: (consent: boolean) => updateAiConsent(projectId, consent),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["project", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => deleteProject(projectId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      navigate("/projects");
    },
  });

  if (projectQuery.isLoading || !projectQuery.data) {
    return <Skeleton className="h-56 w-full" />;
  }

  const project = projectQuery.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Project Settings</h1>
        <p className="text-sm text-muted-foreground">
          Privacy consent, retention, and complete project deletion controls.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>External AI Provider Consent</CardTitle>
          <CardDescription>
            Reverse AI Studio requires explicit consent before any redacted project data is sent to external AI providers (Gemini or OpenAI).
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <p className="text-sm font-medium">
              Current status:{" "}
              <span className={project.external_ai_consent ? "text-emerald-500" : "text-amber-500"}>
                {project.external_ai_consent ? "Consent Granted" : "Consent Disabled (Local Only)"}
              </span>
            </p>
            <p className="text-xs text-muted-foreground">
              Secrets are always redacted before any AI request regardless of this setting.
            </p>
          </div>
          <Button
            variant={project.external_ai_consent ? "outline" : "default"}
            disabled={consentMutation.isPending}
            onClick={() => consentMutation.mutate(!project.external_ai_consent)}
          >
            {project.external_ai_consent ? "Revoke Consent" : "Grant Explicit Consent"}
          </Button>
        </CardContent>
      </Card>

      <Card className="border-destructive/40">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-destructive">
            <ShieldAlert className="h-4 w-4" />
            Danger Zone
          </CardTitle>
          <CardDescription>
            Permanently delete this project, all database metadata, uploaded APK files, and extracted icons.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <Alert variant="destructive" className="text-xs">
            This action cannot be undone. Stored APK artifacts will be removed from disk immediately.
          </Alert>
          <Button
            variant="destructive"
            disabled={deleteMutation.isPending}
            onClick={() => {
              if (window.confirm(`Permanently delete "${project.name}" and all files?`)) {
                deleteMutation.mutate();
              }
            }}
          >
            <Trash2 className="h-4 w-4" />
            {deleteMutation.isPending ? "Deleting..." : "Delete Project Permanently"}
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
