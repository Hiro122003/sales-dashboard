import * as React from "react";

import { cn } from "@/lib/utils";

type Tone = "ok" | "warning" | "error" | "neutral";

const 色: Record<Tone, string> = {
  ok: "bg-emerald-50 text-emerald-700 border-emerald-200",
  warning: "bg-amber-50 text-amber-800 border-amber-200",
  error: "bg-red-50 text-red-700 border-red-200",
  neutral: "bg-gray-100 text-ink border-gray-200",
};

export function Badge({
  tone = "neutral",
  className,
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & { tone?: Tone }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium",
        色[tone],
        className,
      )}
      {...props}
    />
  );
}
