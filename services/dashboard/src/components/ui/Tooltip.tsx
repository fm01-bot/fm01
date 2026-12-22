import { useId, type ReactNode } from "react";

type Props = {
  content: ReactNode;
  /** The trigger. It should be focusable, so keyboard users get the tooltip too. */
  children: ReactNode;
  className?: string;
};

function Bubble({ content, children, className = "", bubbleClass, arrow }: Props & { bubbleClass: string; arrow?: boolean }) {
  const id = useId();
  return (
    <span aria-describedby={id} className={`group/tip relative inline-flex ${className}`}>
      {children}
      <span
        role="tooltip"
        id={id}
        className={`pointer-events-none invisible absolute bottom-full left-1/2 z-40 mb-2 w-max max-w-56 -translate-x-1/2 text-left font-normal normal-case opacity-0 transition-opacity group-focus-within/tip:visible group-focus-within/tip:opacity-100 group-hover/tip:visible group-hover/tip:opacity-100 ${bubbleClass}`}
      >
        {content}
        {arrow && <span aria-hidden="true" className="absolute top-full left-1/2 -translate-x-1/2 border-x-[6px] border-t-[6px] border-x-transparent border-t-tooltip-bg" />}
      </span>
    </span>
  );
}

export function Tooltip(props: Props) {
  return <Bubble {...props} arrow bubbleClass="rounded-lg border border-divider bg-tooltip-bg px-2.5 py-1.5 text-xs text-text shadow-xl" />;
}

export function WarningTooltip(props: Props) {
  return <Bubble {...props} bubbleClass="rounded-lg border-[1.5px] border-primary bg-bg px-3 py-2 text-xs leading-snug text-text shadow-xl" />;
}
