import Link from "next/link";

import { StatusBadge } from "@/components/report/status-badge";
import { VerdictBadge } from "@/components/report/verdict-badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { ReportListItem } from "@/lib/api/client";
import { formatDate, SEVERITY_LABELS } from "@/lib/format";

const COLUMNS = ["ID", "Title", "Status", "Verdict", "Severity", "Created"];

export function ReportsTable({ items }: { items: ReportListItem[] | undefined }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          {COLUMNS.map((column) => (
            <TableHead key={column}>{column}</TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {items
          ? items.map((report) => (
              <TableRow key={report.id}>
                <TableCell className="font-mono">
                  <Link href={`/reports/${report.id}`} className="underline-offset-4 hover:underline">
                    {report.id}
                  </Link>
                </TableCell>
                <TableCell className="max-w-80 truncate">{report.title ?? "Untitled"}</TableCell>
                <TableCell>
                  <StatusBadge status={report.status} stage={report.stage} />
                </TableCell>
                <TableCell>
                  <VerdictBadge
                    verdict={report.verdict}
                    confidence={report.confidence}
                    duplicateOf={report.duplicate_of}
                  />
                </TableCell>
                <TableCell>{report.severity ? SEVERITY_LABELS[report.severity] : "–"}</TableCell>
                <TableCell className="text-muted-foreground">{formatDate(report.created_at)}</TableCell>
              </TableRow>
            ))
          : Array.from({ length: 5 }, (_, row) => (
              <TableRow key={row}>
                {COLUMNS.map((column) => (
                  <TableCell key={column}>
                    <Skeleton className="h-4 w-full" />
                  </TableCell>
                ))}
              </TableRow>
            ))}
      </TableBody>
    </Table>
  );
}
