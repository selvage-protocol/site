import * as React from "react";
import { cn } from "@/lib/utils";

function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-xl border border-surface0 bg-mantle text-text",
        className,
      )}
      {...props}
    />
  );
}

export { Card };
