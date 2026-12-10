"use client";

import { useQuery } from "@tanstack/react-query";

import { Badge } from "@/components/ui/badge";
import { api } from "@/lib/api/client";

export function HealthBadge() {
  const { data, isPending, isError } = useQuery({
    queryKey: ["health"],
    queryFn: async () => {
      const { data, response } = await api().GET("/api/health");
      if (!data) throw new Error(`Health check failed with HTTP ${response.status}`);
      return data;
    },
  });

  if (isPending) return <Badge variant="outline">API…</Badge>;
  if (isError) return <Badge variant="destructive">API down</Badge>;
  return (
    <Badge variant={data.status === "ok" ? "secondary" : "destructive"} title={JSON.stringify(data)}>
      API {data.status}
    </Badge>
  );
}
