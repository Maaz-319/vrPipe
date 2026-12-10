"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/problem";

const MAX_BYTES = 100 * 1024;

function checkFile(file: File): string | null {
  if (!file.name.toLowerCase().endsWith(".md")) return "Pick a Markdown (.md) file.";
  if (file.size === 0) return "This file is empty.";
  if (file.size > MAX_BYTES) return "This file is larger than 100 KB.";
  return null;
}

export function UploadForm() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const upload = useMutation({
    mutationFn: async (picked: File) => {
      const form = new FormData();
      form.append("file", picked);
      return unwrap(
        await api().POST("/api/reports", {
          body: { file: picked.name },
          bodySerializer: () => form,
        }),
      );
    },
    onSuccess: (created) => {
      toast.success(`Uploaded as ${created.id}`);
      router.push(`/reports/${created.id}`);
    },
    onError: (error) => {
      setProblem(error.message);
      toast.error("Upload failed");
    },
  });

  return (
    <Card className="mx-auto w-full max-w-lg">
      <CardHeader>
        <CardTitle>Upload a report</CardTitle>
        <CardDescription>A Markdown file up to 100 KB. The agent starts on it right away.</CardDescription>
      </CardHeader>
      <CardContent>
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (!file) return;
            const invalid = checkFile(file);
            setProblem(invalid);
            if (!invalid) upload.mutate(file);
          }}
        >
          <div className="flex flex-col gap-2">
            <Label htmlFor="report-file">Report file</Label>
            <Input
              id="report-file"
              type="file"
              accept=".md,text/markdown,text/plain"
              onChange={(event) => {
                const picked = event.target.files?.[0] ?? null;
                setFile(picked);
                setProblem(picked ? checkFile(picked) : null);
              }}
            />
          </div>
          {problem && (
            <Alert variant="destructive">
              <AlertTitle>Can&apos;t upload this file</AlertTitle>
              <AlertDescription>{problem}</AlertDescription>
            </Alert>
          )}
          <Button type="submit" disabled={!file || Boolean(problem) || upload.isPending}>
            {upload.isPending ? "Uploading…" : "Upload"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
