import * as React from "react";

import { cn } from "@/lib/utils";

type Variant = "primary" | "outline" | "ghost";
type Size = "sm" | "md";

const 見た目: Record<Variant, string> = {
  primary: "bg-primary text-white hover:opacity-90 border-transparent",
  outline: "bg-white text-ink border-gray-300 hover:bg-gray-50",
  ghost: "bg-transparent text-muted border-transparent hover:bg-gray-100",
};

const 大きさ: Record<Size, string> = {
  sm: "text-xs px-3 py-1.5",
  md: "text-sm px-4 py-2",
};

export type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  size?: Size;
};

export function Button({
  className,
  variant = "primary",
  size = "md",
  ...props
}: ButtonProps) {
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-md border font-medium transition",
        "disabled:cursor-not-allowed disabled:opacity-50",
        見た目[variant],
        大きさ[size],
        className,
      )}
      {...props}
    />
  );
}
