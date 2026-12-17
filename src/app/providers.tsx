"use client";

import { ThemeProvider } from "next-themes";
import * as React from "react";

import { Toaster } from "@/components/ui/toaster";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    // attribute="class" is required: tailwind.config.ts uses darkMode: ["class"] and the palette
    // lives under `.dark` in globals.css, so the next-themes default of data-theme matched
    // nothing and the toggle was a visual no-op (fe-4).
    <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
      {children}
      {/* Mounted exactly once for the whole app: without it every toast - including every error
          report - was silently dropped (fe-1). */}
      <Toaster />
    </ThemeProvider>
  );
}
