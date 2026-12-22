import type { ClipboardEvent } from "react";

/** Cut a string in the middle so its distinguishing end stays visible. */
export function middleTruncate(value: string, max = 28): string {
  if (value.length <= max) return value;
  const keep = max - 1;
  const head = Math.ceil(keep / 2);
  const tail = Math.floor(keep / 2);
  return value.slice(0, head) + "…" + value.slice(value.length - tail);
}

type Props = {
  value: string;
  max?: number;
  className?: string;
};

/**
 * Shows a file name, path or ID cut in the middle. Hovering shows the full
 * value, and copying the text copies the full value, not the shortened one.
 */
export function MiddleTruncate({ value, max = 28, className }: Props) {
  const onCopy = (event: ClipboardEvent<HTMLSpanElement>) => {
    event.clipboardData.setData("text/plain", value);
    event.preventDefault();
  };
  return (
    <span className={className ? `mid-trunc ${className}` : "mid-trunc"} title={value} onCopy={onCopy}>
      {middleTruncate(value, max)}
    </span>
  );
}
