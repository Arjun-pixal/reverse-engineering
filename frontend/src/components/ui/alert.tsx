import * as React from "react";
import { cn } from "@/lib/utils";

export function Alert({
  variant = "info",
  className,
  children,
}: {
  variant?: "info" | "warning" | "destructive" | "success";
  className?: string;
  children: React.ReactNode;
}) {
  const styles = {
    info: "border-primary/30 bg-primary/10 text-foreground",
    warning: "border-amber-500/30 bg-amber-500/10 text-foreground",
    destructive: "border-destructive/40 bg-destructive/10 text-destructive",
    success: "border-emerald-500/30 bg-emerald-500/10 text-foreground",
  };
  return (
    <div className={cn("rounded-md border p-3.5 text-sm", styles[variant], className)}>
      {children}
    </div>
  );
}
