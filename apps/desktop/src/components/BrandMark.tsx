import type { ReactElement } from "react";

interface BrandMarkProps {
  healthy?: boolean;
  size?: number;
  withWordmark?: boolean;
}

/**
 * The Watch Ledger mark: a sealed record with a signal line of human authority.
 * Drawn from geometry rather than a gradient so it survives every theme.
 */
export function BrandMark({
  healthy = true,
  size = 24,
  withWordmark = false,
}: BrandMarkProps): ReactElement {
  return (
    <span className="guard-brand-lockup">
      <svg
        width={size}
        height={size}
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="brand-mark"
        aria-hidden="true"
      >
        <path
          d="M18 3.5 31 8v9.5c0 7.4-5.2 13-13 15.5C10.2 30.5 5 24.9 5 17.5V8L18 3.5Z"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinejoin="round"
        />
        <path
          d="M11.5 12.5h13M11.5 17h7.5"
          stroke="currentColor"
          strokeWidth="1.4"
          strokeLinecap="round"
          opacity="0.5"
        />
        <path d="M11.5 23.5h13" stroke="var(--accent)" strokeWidth="1.8" strokeLinecap="round" />
        <rect
          x="22.5"
          y="14.8"
          width="4.2"
          height="4.2"
          fill={healthy ? "var(--mint-fg)" : "var(--warn-fg)"}
        />
      </svg>
      {withWordmark && (
        <span className="guard-wordmark">
          <span className="guard-wordmark-g">G</span>
          <span className="guard-wordmark-rest">uard</span>
        </span>
      )}
    </span>
  );
}
