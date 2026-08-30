/**
 * Minimal inline icon set.
 *
 * Hand-rolled rather than pulled from an icon package: we need eight shapes,
 * and a dependency for that would be dead weight in the bundle.
 */

type IconProps = { className?: string; strokeWidth?: number };

function base(className?: string) {
  return `h-4 w-4 shrink-0 ${className ?? ""}`.trim();
}

const common = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
};

export const IconCheck = ({ className, strokeWidth = 2 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="m20 6-11 11L4 12" />
  </svg>
);

export const IconArrowRight = ({ className, strokeWidth = 2 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="M5 12h14M13 6l6 6-6 6" />
  </svg>
);

export const IconChevronDown = ({ className, strokeWidth = 2 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="m6 9 6 6 6-6" />
  </svg>
);

export const IconClose = ({ className, strokeWidth = 2 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="M18 6 6 18M6 6l12 12" />
  </svg>
);

export const IconTarget = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <circle cx="12" cy="12" r="9" />
    <circle cx="12" cy="12" r="5" />
    <circle cx="12" cy="12" r="1.5" />
  </svg>
);

export const IconRoute = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <circle cx="6" cy="6" r="2.5" />
    <circle cx="18" cy="18" r="2.5" />
    <path d="M8.5 6H14a4 4 0 0 1 0 8h-4a4 4 0 0 0 0 8h5.5" />
  </svg>
);

export const IconChart = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />
  </svg>
);

export const IconChat = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="M21 12a8 8 0 0 1-8 8H7l-4 3v-4.5A8 8 0 0 1 3 12a8 8 0 0 1 8-8h2a8 8 0 0 1 8 8Z" />
  </svg>
);

export const IconBriefcase = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <rect x="2.5" y="7" width="19" height="13" rx="2" />
    <path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M2.5 12h19" />
  </svg>
);

export const IconClock = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7v5l3 2" />
  </svg>
);

export const IconAlert = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="M12 4.5 2.5 20h19L12 4.5ZM12 10v4M12 17.5h.01" />
  </svg>
);

export const IconInfo = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <circle cx="12" cy="12" r="9" />
    <path d="M12 11v5M12 7.5h.01" />
  </svg>
);

export const IconExternal = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" />
  </svg>
);

export const IconSend = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="M21 3 10.5 13.5M21 3l-6.5 18-4-8-8-4L21 3Z" />
  </svg>
);

export const IconRefresh = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="M20 11a8 8 0 1 0-.6 4M20 5v6h-6" />
  </svg>
);

export const IconLayers = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="m12 3 9 5-9 5-9-5 9-5ZM3 13l9 5 9-5" />
  </svg>
);

export const IconPlay = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="M6 4.5v15l13-7.5-13-7.5Z" />
  </svg>
);

export const IconBook = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="M4 4.5A1.5 1.5 0 0 1 5.5 3H19v16H5.5A1.5 1.5 0 0 0 4 20.5v-16ZM4 20.5A1.5 1.5 0 0 1 5.5 19H19v2H5.5A1.5 1.5 0 0 1 4 20.5Z" />
  </svg>
);

export const IconWrench = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <path d="M15.5 3.5a5 5 0 0 0-5.9 6.4L3 16.5V21h4.5l6.6-6.6a5 5 0 0 0 6.4-5.9l-3 3-2.8-.7-.7-2.8 3-3Z" />
  </svg>
);

export const IconUser = ({ className, strokeWidth = 1.8 }: IconProps) => (
  <svg {...common} strokeWidth={strokeWidth} className={base(className)} aria-hidden="true">
    <circle cx="12" cy="8" r="3.5" />
    <path d="M4.5 20a7.5 7.5 0 0 1 15 0" />
  </svg>
);

/** Resource-type glyph, so a card reads at a glance. */
export function ResourceTypeIcon({ type, className }: { type: string; className?: string }) {
  switch (type) {
    case "video":
      return <IconPlay className={className} />;
    case "project":
    case "practice":
      return <IconWrench className={className} />;
    case "book":
    case "article":
    case "documentation":
      return <IconBook className={className} />;
    default:
      return <IconLayers className={className} />;
  }
}
