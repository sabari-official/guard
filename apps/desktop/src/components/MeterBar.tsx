import type { ReactElement } from "react";

interface MeterBarProps {
  label: string;
  valuePct: number;
  detail: string;
  tone?: "accent" | "ok" | "warn" | "danger" | "iris";
}

export function MeterBar({
  label,
  valuePct,
  detail,
  tone = "accent",
}: MeterBarProps): ReactElement {
  const clamped = Math.max(0, Math.min(100, valuePct));
  return (
    <div className="meter-block">
      <div className="meter-head">
        <span>{label}</span>
        <strong className="mono-num">{detail}</strong>
      </div>
      <div
        className="meter-track"
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(clamped)}
      >
        <div
          className={`meter-fill ${tone}`}
          style={{ transform: `scaleX(${String(clamped / 100)})` }}
        />
      </div>
    </div>
  );
}
