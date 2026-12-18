"use client";

import { useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from "react";

// Green "saved" look layered over any button style (important so it beats gradients).
const SAVED_CLS = "border-green-600! bg-green-600! bg-none! text-white!";

type Props = Omit<ButtonHTMLAttributes<HTMLButtonElement>, "onClick" | "children"> & {
  /** Return false (or throw) on failure — anything else counts as saved. */
  onSave: () => Promise<boolean | void> | boolean | void;
  children: ReactNode;
  savedLabel?: ReactNode;
};

/** A Save button that shows "Saving…", then a green "✓ Saved" for 2s on success. */
export function SaveButton({ onSave, children, savedLabel = "✓ Saved", className = "", disabled, ...rest }: Props) {
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    []
  );

  const click = async () => {
    if (state === "saving") return;
    setState("saving");
    let ok = false;
    try {
      ok = (await onSave()) !== false;
    } catch {
      ok = false;
    }
    if (!ok) {
      setState("idle");
      return;
    }
    setState("saved");
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setState("idle"), 2000);
  };

  return (
    <button
      type="button"
      {...rest}
      onClick={click}
      disabled={disabled || state === "saving"}
      className={`${className} ${state === "saved" ? SAVED_CLS : ""}`}
    >
      {state === "saved" ? savedLabel : state === "saving" ? "Saving…" : children}
    </button>
  );
}
