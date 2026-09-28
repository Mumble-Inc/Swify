import { motion } from "motion/react";

import type { CssRect } from "../lib/coordinates";
import "./TargetHighlight.css";

export type HighlightState = "acquiring" | "waiting" | "verified";

type Props = {
  rect: CssRect;
  state: HighlightState;
};

/**
 * The ring around the control the user should use.
 *
 * Corner brackets rather than a full outline: they read as a reticle locking onto
 * something, they stay legible over any content, and they leave the control's own
 * edges visible so the user can still see what they are clicking.
 */
export function TargetHighlight({ rect, state }: Props) {
  return (
    <motion.div
      className="highlight"
      data-state={state}
      style={{ left: rect.x, top: rect.y, width: rect.width, height: rect.height }}
      initial={{ opacity: 0, scale: 1.16 }}
      animate={{
        opacity: 1,
        scale: state === "verified" ? 0.97 : 1,
      }}
      exit={{ opacity: 0, scale: 1.05 }}
      transition={{ type: "spring", stiffness: 320, damping: 26, mass: 0.6 }}
    >
      <span className="highlight__edge" aria-hidden />
      <span className="highlight__corner highlight__corner--tl" aria-hidden />
      <span className="highlight__corner highlight__corner--tr" aria-hidden />
      <span className="highlight__corner highlight__corner--bl" aria-hidden />
      <span className="highlight__corner highlight__corner--br" aria-hidden />
      {state === "waiting" && <span className="highlight__breathe" aria-hidden />}
    </motion.div>
  );
}
