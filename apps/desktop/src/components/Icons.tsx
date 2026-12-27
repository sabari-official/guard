import type { ReactElement } from "react";

interface IconProps {
  size?: number;
  className?: string;
}

export function DashboardIcon({ size = 16, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <rect
        x="2.5"
        y="2.5"
        width="6.2"
        height="6.2"
        rx="1.6"
        stroke="currentColor"
        strokeWidth="1.6"
      />
      <rect
        x="11.3"
        y="2.5"
        width="6.2"
        height="6.2"
        rx="1.6"
        stroke="currentColor"
        strokeWidth="1.6"
      />
      <rect
        x="2.5"
        y="11.3"
        width="6.2"
        height="6.2"
        rx="1.6"
        stroke="currentColor"
        strokeWidth="1.6"
      />
      <rect
        x="11.3"
        y="11.3"
        width="6.2"
        height="6.2"
        rx="1.6"
        stroke="currentColor"
        strokeWidth="1.6"
      />
    </svg>
  );
}

export function AirlockIcon({ size = 16, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M10 2.3L4 4.7V9.8C4 13.8 6.6 16.9 10 18.2C13.4 16.9 16 13.8 16 9.8V4.7L10 2.3Z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <path
        d="M7.6 10.2L9.3 11.9L12.7 8.4"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function SparkAiIcon({ size = 16, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M10 2.4L11.7 7.1L16.4 8.8L11.7 10.5L10 15.2L8.3 10.5L3.6 8.8L8.3 7.1L10 2.4Z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <circle cx="15.4" cy="14.9" r="1.4" fill="currentColor" />
    </svg>
  );
}

export function ActivityIcon({ size = 16, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M2.5 10.2H5.6L7.6 5.2L11.2 14.8L13.6 8.7L15 10.2H17.5"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function FolderIcon({ size = 16, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M2.6 5.2C2.6 4.3 3.3 3.6 4.2 3.6H7.8L9.5 5.4H15.8C16.7 5.4 17.4 6.1 17.4 7V14.8C17.4 15.7 16.7 16.4 15.8 16.4H4.2C3.3 16.4 2.6 15.7 2.6 14.8V5.2Z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function SearchIcon({ size = 14, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <circle cx="8.8" cy="8.8" r="5.6" stroke="currentColor" strokeWidth="1.6" />
      <path
        d="M13.1 13.1L17.1 17.1"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function InspectorIcon({ size = 15, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <rect
        x="2.6"
        y="3.2"
        width="14.8"
        height="13.6"
        rx="2"
        stroke="currentColor"
        strokeWidth="1.6"
      />
      <line x1="12.2" y1="3.4" x2="12.2" y2="16.6" stroke="currentColor" strokeWidth="1.6" />
    </svg>
  );
}

export function RefreshIcon({ size = 15, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M16.2 6.8A6.7 6.7 0 0 0 4.6 6.2M3.8 13.2A6.7 6.7 0 0 0 15.4 13.8"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <path
        d="M13.2 7H16.6V3.6M6.8 13H3.4V16.4"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function RestartIcon({ size = 15, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path d="M10 2.8V8.8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      <path
        d="M6.1 4.9A6.4 6.4 0 1 0 13.9 4.9"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function SidebarToggleIcon({
  collapsed = false,
  size = 15,
}: {
  collapsed?: boolean;
  size?: number;
}): ReactElement {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" aria-hidden="true">
      <rect
        x="2.6"
        y="3.2"
        width="14.8"
        height="13.6"
        rx="2"
        stroke="currentColor"
        strokeWidth="1.6"
      />
      <line x1="7.4" y1="3.4" x2="7.4" y2="16.6" stroke="currentColor" strokeWidth="1.6" />
      <path
        d={collapsed ? "M10.4 7.8L12.6 10L10.4 12.2" : "M12.6 7.8L10.4 10L12.6 12.2"}
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function ThemePaletteIcon({ size = 14, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <circle cx="10" cy="10" r="6.8" stroke="currentColor" strokeWidth="1.6" />
      <path d="M10 3.2V16.8A6.8 6.8 0 0 0 10 3.2Z" fill="currentColor" fillOpacity="0.28" />
    </svg>
  );
}

export function DockerCubeIcon({ size = 15, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M10 2.6L16.5 6.3V13.7L10 17.4L3.5 13.7V6.3L10 2.6Z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <path d="M3.7 6.4L10 10L16.3 6.4M10 10V17.2" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

export function UploadFolderIcon({ size = 24, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <path
        d="M3 6.5C3 5.4 3.9 4.5 5 4.5H9.2L11.2 6.8H19C20.1 6.8 21 7.7 21 8.8V17.5C21 18.6 20.1 19.5 19 19.5H5C3.9 19.5 3 18.6 3 17.5V6.5Z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinejoin="round"
      />
      <path
        d="M12 15.8V10.4M9.5 12.6L12 10.1L14.5 12.6"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function SettingsGearIcon({ size = 16, className = "" }: IconProps): ReactElement {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <circle cx="10" cy="10" r="2.7" stroke="currentColor" strokeWidth="1.6" />
      <path
        d="M10 2.5V4.4M10 15.6V17.5M2.5 10H4.4M15.6 10H17.5M4.7 4.7L6.1 6.1M13.9 13.9L15.3 15.3M15.3 4.7L13.9 6.1M6.1 13.9L4.7 15.3"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}
