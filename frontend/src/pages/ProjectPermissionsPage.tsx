import { useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { KeyRound, Search } from "lucide-react";
import { getProject } from "@/api/projects";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";

export function ProjectPermissionsPage() {
  const { projectId = "" } = useParams();
  const [filter, setFilter] = useState("");

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => getProject(projectId),
    enabled: Boolean(projectId),
  });

  if (projectQuery.isLoading) {
    return <Skeleton className="h-64 w-full" />;
  }

  const permissions = projectQuery.data?.latest_metadata?.declared_permissions ?? [];
  const filtered = permissions.filter((perm) =>
    perm.toLowerCase().includes(filter.trim().toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Declared Permissions</h1>
        <p className="text-sm text-muted-foreground">
          Extracted directly from <span className="font-mono">AndroidManifest.xml</span>. Declaration does not guarantee runtime usage.
        </p>
      </div>

      <Alert variant="info" className="text-xs">
        Static analysis only reports permissions declared in the manifest. Full permission classification and usage context analysis are scheduled for Phase 3/6.
      </Alert>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-4">
          <div>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-primary" />
              Manifest Permissions ({permissions.length})
            </CardTitle>
            <CardDescription>Filtered results: {filtered.length}</CardDescription>
          </div>
          <div className="relative w-full max-w-xs">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="pl-8"
              placeholder="Filter permissions..."
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
        </CardHeader>
        <CardContent>
          {permissions.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              No declared permissions found yet. Upload an APK in Overview to extract manifest permissions.
            </p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {filtered.map((perm) => (
                <Badge key={perm} variant="outline" className="font-mono text-xs py-1 px-2.5">
                  {perm}
                </Badge>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
