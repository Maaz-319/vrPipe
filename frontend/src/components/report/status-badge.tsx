import { Badge } from "@/components/ui/badge";
import type { Status } from "@/lib/api/client";
import { STATUS_LABELS } from "@/lib/format";

const VARIANTS: Record<Status, "default" | "secondary" | "destructive" | "outline"> = {
  uploaded: "outline",
  processing: "outline",
  awaiting_review: "default",
  approved_pr_opened: "secondary",
  approved_closed: "secondary",
  rejected: "secondary",
  auto_closed: "secondary",
  failed: "destructive",
};

export function StatusBadge({ status }: { status: Status }) {
  return <Badge variant={VARIANTS[status]}>{STATUS_LABELS[status]}</Badge>;
}
