"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { fetchSettings, SETTINGS_KEY } from "@/components/shell/queries";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { api, type Schemas } from "@/lib/api/client";
import { formatDate, formatRelative } from "@/lib/format";
import { unwrap } from "@/lib/problem";

type Settings = Schemas["SettingsResponse"];

export function ReviewAllSwitch() {
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: SETTINGS_KEY, queryFn: fetchSettings });

  const save = useMutation({
    mutationFn: async (reviewAll: boolean) =>
      unwrap(await api().PUT("/api/settings", { body: { review_all: reviewAll } })),
    onMutate: async (reviewAll) => {
      await queryClient.cancelQueries({ queryKey: SETTINGS_KEY });
      const previous = queryClient.getQueryData<Settings>(SETTINGS_KEY);
      if (previous) queryClient.setQueryData<Settings>(SETTINGS_KEY, { ...previous, review_all: reviewAll });
      return { previous };
    },
    onSuccess: (saved) => {
      queryClient.setQueryData(SETTINGS_KEY, saved);
      toast.success(saved.review_all ? "All reports go to review" : "Only Confirmed reports go to review");
    },
    onError: (error, _reviewAll, context) => {
      if (context?.previous) queryClient.setQueryData(SETTINGS_KEY, context.previous);
      toast.error(error.message);
    },
  });

  if (settings.isPending) return <Skeleton className="h-16 w-full" />;
  if (settings.error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Couldn&apos;t load settings</AlertTitle>
        <AlertDescription>{settings.error.message}</AlertDescription>
      </Alert>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-4">
        <Label htmlFor="review-all" className="text-base">
          Send all reports to human review
        </Label>
        <Switch
          id="review-all"
          checked={settings.data.review_all}
          onCheckedChange={(checked) => save.mutate(checked)}
        />
      </div>
      <p className="max-w-prose text-sm text-muted-foreground">
        When on, every report waits for your decision, not only Confirmed ones. This applies to
        reports that reach review after you change it.
      </p>
      <p className="text-xs text-muted-foreground" title={formatDate(settings.data.updated_at)}>
        Last changed {formatRelative(settings.data.updated_at)}
      </p>
    </div>
  );
}
