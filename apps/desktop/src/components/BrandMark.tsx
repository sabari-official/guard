import type { ReactElement } from "react";

interface BrandMarkProps {
  healthy?: boolean;
  size?: number;
}

export function BrandMark({ healthy = true, size = 26 }: BrandMarkProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className="brand-mark"
      aria-hidden="true"
    >
      <polygon
        points="10,2 22,2 30,10 30,22 22,30 10,30 2,22 2,10"
        fill="#191c22"
        stroke="#e89b3c"
        strokeWidth="2.2"
      />
      <rect x="8.5" y="9.5" width="15" height="3" rx="1" fill="#f2f0ec" />
      <rect x="8.5" y="14.5" width="10" height="3" rx="1" fill="#b497ff" />
      <rect x="8.5" y="19.5" width="15" height="3" rx="1" fill={healthy ? "#4fd1a5" : "#ecc06f"} />
    </svg>
  );
}
