import { Link } from "react-router-dom";
import { Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export function AnalysisEmptyState({
  projectId,
  title,
  description,
}: {
  projectId: string;
  title: string;
  description: string;
}) {
  return (
    <Card className="p-8 text-center">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription className="mx-auto max-w-md">{description}</CardDescription>
      </CardHeader>
      <CardContent>
        <Link to={`/projects/${projectId}`}>
          <Button>
            <Play className="h-4 w-4" />
            Go to Overview & Run Static Analysis
          </Button>
        </Link>
      </CardContent>
    </Card>
  );
}
