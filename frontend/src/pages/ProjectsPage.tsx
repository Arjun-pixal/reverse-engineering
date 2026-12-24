import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  FolderKanban,
  Package,
  Plus,
  Trash2,
} from "lucide-react";
import { createProject, deleteProject, listProjects } from "@/api/projects";
import { extractErrorMessage } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { formatBytes, formatDate } from "@/lib/utils";

export function ProjectsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: listProjects,
  });

  const createMutation = useMutation({
    mutationFn: createProject,
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      setName("");
      setDescription("");
      setShowCreate(false);
      navigate(`/projects/${created.id}`);
    },
    onError: (err) => setFormError(extractErrorMessage(err)),
  });

  const deleteMutation = useMutation({
    mutationFn: deleteProject,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  function handleCreate(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    if (name.trim().length < 2) {
      setFormError("Project name must be at least 2 characters.");
      return;
    }
    createMutation.mutate({ name: name.trim(), description: description.trim() || undefined });
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Projects</h1>
          <p className="text-sm text-muted-foreground">
            Create an isolated workspace for each authorized Android APK you want to inspect.
          </p>
        </div>
        <Button onClick={() => setShowCreate((v) => !v)}>
          <Plus className="h-4 w-4" />
          New Project
        </Button>
      </div>

      {showCreate && (
        <Card>
          <CardHeader>
            <CardTitle>Create analysis project</CardTitle>
            <CardDescription>
              After creating a project, you can upload an APK to extract its real static metadata.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreate} className="space-y-4">
              {formError && <Alert variant="destructive">{formError}</Alert>}
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-muted-foreground" htmlFor="proj-name">
                    Project name
                  </label>
                  <Input
                    id="proj-name"
                    required
                    placeholder="e.g. Mobile Banking v3.2 Audit"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-muted-foreground" htmlFor="proj-desc">
                    Description (optional)
                  </label>
                  <Input
                    id="proj-desc"
                    placeholder="Scope or authorization reference"
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                  />
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Button type="submit" disabled={createMutation.isPending}>
                  {createMutation.isPending ? "Creating..." : "Create Project"}
                </Button>
                <Button type="button" variant="ghost" onClick={() => setShowCreate(false)}>
                  Cancel
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {projectsQuery.isLoading && (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <Card key={i} className="p-5">
              <Skeleton className="h-5 w-40" />
              <Skeleton className="mt-3 h-4 w-full" />
              <Skeleton className="mt-5 h-8 w-24" />
            </Card>
          ))}
        </div>
      )}

      {projectsQuery.isError && (
        <Alert variant="destructive">
          Failed to load projects: {extractErrorMessage(projectsQuery.error)}
        </Alert>
      )}

      {projectsQuery.data && projectsQuery.data.length === 0 && (
        <Card className="p-12 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-muted text-muted-foreground">
            <FolderKanban className="h-6 w-6" />
          </div>
          <h3 className="text-base font-medium">No projects yet</h3>
          <p className="mt-1 text-sm text-muted-foreground">
            Create your first project to upload an APK and inspect its metadata, permissions, and signing info.
          </p>
          <Button className="mt-4" onClick={() => setShowCreate(true)}>
            <Plus className="h-4 w-4" />
            Create First Project
          </Button>
        </Card>
      )}

      {projectsQuery.data && projectsQuery.data.length > 0 && (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {projectsQuery.data.map((project) => {
            const latest = project.latest_artifact;
            const meta = latest?.metadata;
            return (
              <Card key={project.id} className="flex flex-col justify-between transition-colors hover:border-primary/40">
                <CardHeader>
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <CardTitle className="truncate">{project.name}</CardTitle>
                      {project.description && (
                        <CardDescription className="mt-1 line-clamp-2">
                          {project.description}
                        </CardDescription>
                      )}
                    </div>
                    <Badge variant={project.status === "uploaded" ? "success" : "secondary"}>
                      {project.status}
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  {latest ? (
                    <div className="space-y-1.5 rounded-md border border-border bg-muted/30 p-3 text-xs">
                      <div className="flex items-center gap-1.5 font-medium">
                        <Package className="h-3.5 w-3.5 text-primary" />
                        <span className="truncate">
                          {meta?.package_name || latest.original_filename}
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-muted-foreground">
                        <span>{meta?.version_name ? `v${meta.version_name}` : "Version N/A"}</span>
                        <span>{formatBytes(latest.file_size_bytes)}</span>
                      </div>
                      <p className="font-mono text-[10px] text-muted-foreground">
                        SHA-256: {latest.sha256.slice(0, 16)}…
                      </p>
                    </div>
                  ) : (
                    <div className="rounded-md border border-dashed border-border p-3 text-xs text-muted-foreground">
                      No APK uploaded yet.
                    </div>
                  )}

                  <div className="flex items-center justify-between pt-1">
                    <span className="text-[11px] text-muted-foreground">
                      Updated {formatDate(project.updated_at)}
                    </span>
                    <div className="flex items-center gap-1">
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 text-muted-foreground hover:text-destructive"
                        title="Delete project and files"
                        onClick={() => {
                          if (window.confirm(`Delete "${project.name}" and all uploaded APK files?`)) {
                            deleteMutation.mutate(project.id);
                          }
                        }}
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                      <Link to={`/projects/${project.id}`}>
                        <Button size="sm" variant="outline">
                          Open
                          <ArrowRight className="h-3.5 w-3.5" />
                        </Button>
                      </Link>
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
