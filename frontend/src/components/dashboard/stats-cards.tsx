import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import type { Schemas } from "@/lib/api/client";

type Stats = Schemas["ReportStatsResponse"];

const CARDS: { key: keyof Omit<Stats, "by_verdict">; label: string; hint?: string }[] = [
  { key: "total", label: "Total reports" },
  { key: "awaiting_review", label: "Review queue" },
  { key: "auto_closed", label: "Auto-closed", hint: "Reports you didn't have to read" },
  { key: "processing", label: "Processing" },
  { key: "failed", label: "Failed" },
];

export function StatsCards({ stats }: { stats: Stats | undefined }) {
  return (
    <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
      {CARDS.map(({ key, label, hint }) => (
        <Card key={key} size="sm">
          <CardHeader>
            <CardDescription>{label}</CardDescription>
            <CardTitle className="text-2xl">
              {stats ? stats[key] : <Skeleton className="h-7 w-10" />}
            </CardTitle>
          </CardHeader>
          {hint && (
            <CardContent className="text-xs text-muted-foreground">{hint}</CardContent>
          )}
        </Card>
      ))}
    </div>
  );
}
