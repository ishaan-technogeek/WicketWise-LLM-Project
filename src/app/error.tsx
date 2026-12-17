"use client";

import { useEffect } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

/**
 * Route error boundary (fe-19). Without it a single throw during render - a corrupt localStorage
 * value used to be enough - white-screened the whole app with no way back.
 */
export default function RouteError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <Card className="w-full max-w-md">
        <CardHeader className="space-y-2">
          <CardTitle asChild>
            <h1>Something went wrong</h1>
          </CardTitle>
          <CardDescription>
            WicketWise hit an unexpected error. You can try that again.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {error.message ? (
            <p className="whitespace-pre-wrap text-sm text-muted-foreground">{error.message}</p>
          ) : null}
          {error.digest ? (
            <p className="text-xs text-muted-foreground">Reference: {error.digest}</p>
          ) : null}
          <Button onClick={reset}>Try again</Button>
        </CardContent>
      </Card>
    </div>
  );
}
