import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Schemas } from "@/lib/api/client";
import { isLabelKey, VERDICT_LABELS } from "@/lib/format";
import { cn } from "@/lib/utils";

function verdictLabel(value: string): string {
  if (value === "failed") return "Failed";
  return isLabelKey(VERDICT_LABELS, value) ? VERDICT_LABELS[value] : value;
}

export function ConfusionMatrix({ confusion }: { confusion: Schemas["Confusion"] }) {
  return (
    <div className="overflow-x-auto">
      <Table className="text-xs">
        <TableHeader>
          <TableRow>
            <TableHead>Expected ↓ / Predicted →</TableHead>
            {confusion.labels.map((label) => (
              <TableHead key={label} className="text-center whitespace-normal">
                {verdictLabel(label)}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {confusion.matrix.map((row, rowIndex) => (
            <TableRow key={confusion.labels[rowIndex]}>
              <TableCell className="font-medium">
                {verdictLabel(confusion.labels[rowIndex])}
              </TableCell>
              {row.map((count, columnIndex) => (
                <TableCell
                  key={confusion.labels[columnIndex]}
                  className={cn(
                    "text-center",
                    count === 0 && "text-muted-foreground",
                    rowIndex === columnIndex && "bg-muted font-semibold",
                  )}
                >
                  {count}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
