"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api/client";
import { formatDate } from "@/lib/format";
import { unwrap } from "@/lib/problem";

export function ReviewAllSwitch() {
  const queryClient = useQueryClient();
  const settings = useQuery({
    queryKey: ["settings"],
    queryFn: async () => unwrap(await api().GET("/api/settings")),
  });

  const save = useMutation({
    mutationFn: async (reviewAll: boolean) =>
      unwrap(await api().PUT("/api/settings", { body: { review_all: reviewAll } })),
    onSuccess: (saved) => {
      queryClient.setQueryData(["settings"], saved);
      toast.success(saved.review_all ? "All reports go to review" : "Only Confirmed reports go to review");
    },
    onError: (error) => toast.error(error.message),
  });

  return (
    <Card className="max-w-2xl">
      <CardHeader>
        <CardTitle>Review routing</CardTitle>
        <CardDescription>
          By default only Confirmed reports wait for a human. Every other verdict is auto-closed with
          its evidence kept. The change applies to reports that reach routing after you switch it.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {settings.isPending ? (
          <Skeleton className="h-6 w-72" />
        ) : settings.error ? (
          <Alert variant="destructive">
            <AlertTitle>Couldn&apos;t load settings</AlertTitle>
            <AlertDescription>{settings.error.message}</AlertDescription>
          </Alert>
        ) : (
          <div className="flex flex-col gap-2">
            <div className="flex items-center gap-3">
              <Switch
                id="review-all"
                checked={settings.data.review_all}
                disabled={save.isPending}
                onCheckedChange={(checked) => save.mutate(checked)}
              />
              <Label htmlFor="review-all">Send all reports to human review</Label>
            </div>
            <p className="text-xs text-muted-foreground">
              Last changed {formatDate(settings.data.updated_at)}
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
