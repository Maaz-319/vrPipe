import { Badge } from "@/components/ui/badge";
import type { Verdict } from "@/lib/api/client";
import { VERDICT_LABELS } from "@/lib/format";

export function VerdictBadge({ verdict }: { verdict: Verdict | null }) {
  if (!verdict) return <span className="text-muted-foreground">–</span>;
  const confirmed = verdict === "confirmed_fix_verified" || verdict === "confirmed_not_fixed";
  return (
    <Badge variant={confirmed ? "default" : "outline"}>{VERDICT_LABELS[verdict]}</Badge>
  );
}
