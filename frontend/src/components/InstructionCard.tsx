import { motion } from "motion/react";
import { forwardRef } from "react";

import type { Placement } from "../lib/placement";
import { SwifyMark, type MarkState } from "./SwifyMark";
import "./InstructionCard.css";

type Props = {
  instruction: string;
  stepNumber: number;
  stepTotal: number;
  placement: Placement | null;
  mark: MarkState;
  /** Shown when there is no target: the card carries the whole message. */
  standalone?: boolean;
};

/**
 * The instruction, attached to the target.
 *
 * Compact and single-purpose: one line of imperative text, a step count, and a notch
 * that points back at the ring so the pairing is unambiguous. Never a modal, never a
 * bottom sheet.
 */
export const InstructionCard = forwardRef<HTMLDivElement, Props>(
  function InstructionCard(
    { instruction, stepNumber, stepTotal, placement, mark, standalone = false },
    ref,
  ) {
    // Slide in from the side the card sits on, so the motion reads as coming from
    // the target rather than arriving from nowhere.
    const offset = { below: -6, above: 6, right: -6, left: 6 }[
      placement?.side ?? "above"
    ];
    const axis = placement?.side === "right" || placement?.side === "left" ? "x" : "y";

    return (
      <motion.div
        ref={ref}
        className="instruction"
        data-side={placement?.side ?? "above"}
        data-standalone={standalone || undefined}
        style={{
          top: placement?.top ?? 0,
          left: placement?.left ?? 0,
          // Hidden until measured, so the card never flashes at the origin.
          visibility: placement ? "visible" : "hidden",
          ["--notch" as string]: `${placement?.notchOffset ?? 0}px`,
        }}
        initial={{ opacity: 0, [axis]: offset, scale: 0.98 }}
        animate={{ opacity: 1, [axis]: 0, scale: 1 }}
        exit={{ opacity: 0, scale: 0.98 }}
        transition={{ type: "spring", stiffness: 420, damping: 32, mass: 0.5 }}
        role="status"
        aria-live="polite"
      >
        {!standalone && <span className="instruction__notch" aria-hidden />}
        <SwifyMark state={mark} size={20} />
        <p className="instruction__text">{instruction}</p>
        {stepTotal > 1 && (
          <span className="instruction__count" aria-label={`Step ${stepNumber} of ${stepTotal}`}>
            {stepNumber}<span className="instruction__count-sep">/</span>{stepTotal}
          </span>
        )}
      </motion.div>
    );
  },
);
