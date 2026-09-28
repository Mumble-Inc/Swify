import { motion } from "motion/react";

import "./SwifyMark.css";

/** What the mark is reporting. Colour and motion follow state, not decoration. */
export type MarkState = "idle" | "thinking" | "guiding" | "verified" | "problem";

type Props = {
  state?: MarkState;
  /** 20px inline, 28px command bar, 44px hero. */
  size?: number;
};

/**
 * The Swify gem.
 *
 * A cut octagon rather than a circle: crisp geometry is part of the identity, and it
 * distinguishes Swify from the round glowing orb every AI product ships. Facets are
 * flat fills at different opacities — one restrained gradient for the body, no blur.
 */
export function SwifyMark({ state = "idle", size = 28 }: Props) {
  const spinning = state === "thinking";

  return (
    <span
      className="mark"
      data-state={state}
      style={{ width: size, height: size }}
      role="img"
      aria-label={`Swify ${state}`}
    >
      <motion.svg
        viewBox="0 0 32 32"
        width={size}
        height={size}
        aria-hidden
        animate={spinning ? { rotate: 360 } : { rotate: 0 }}
        transition={
          spinning
            ? { duration: 2.4, repeat: Infinity, ease: "linear" }
            : { type: "spring", stiffness: 260, damping: 22 }
        }
      >
        <defs>
          <linearGradient id="swify-body" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="var(--mark-light)" />
            <stop offset="100%" stopColor="var(--mark-deep)" />
          </linearGradient>
        </defs>

        {/* Body: an octagon with a 1px inner stroke for a cut edge. */}
        <path
          className="mark__body"
          d="M11 2.6h10L29.4 11v10L21 29.4H11L2.6 21V11z"
          fill="url(#swify-body)"
        />
        <path
          className="mark__edge"
          d="M11 2.6h10L29.4 11v10L21 29.4H11L2.6 21V11z"
          fill="none"
          strokeWidth="1.1"
        />
        {/* Top-left facet catches the light. */}
        <path className="mark__facet" d="M11 2.6h10L16 9.4z" />
        {/* Core: the one saturated element, so the eye lands here. */}
        <path className="mark__core" d="M16 9.4 22.6 16 16 22.6 9.4 16z" />
      </motion.svg>
    </span>
  );
}
