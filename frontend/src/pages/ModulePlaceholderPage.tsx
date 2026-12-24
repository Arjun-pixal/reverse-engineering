import { Clock } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

interface ModulePlaceholderPageProps {
  title: string;
  phase: string;
  description: string;
  plannedCapabilities: string[];
}

export function ModulePlaceholderPage({
  title,
  phase,
  description,
  plannedCapabilities,
}: ModulePlaceholderPageProps) {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        <Badge variant="outline">{phase}</Badge>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-primary" />
            Planned Module — No Fabricated Data
          </CardTitle>
          <CardDescription>{description}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Scheduled Capabilities
          </p>
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-muted-foreground">
            {plannedCapabilities.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}
