import { motion } from "motion/react";
import "./SwifyOrb.css";

export type SwifyOrbState =
  | "idle"
  | "listening"
  | "thinking"
  | "guiding"
  | "success"
  | "error";

type SwifyOrbProps = {
  state: SwifyOrbState;
  size?: "sm" | "md";
  className?: string;
};

export function SwifyOrb({ state, size = "md", className = "" }: SwifyOrbProps) {
  const dim = size === "sm" ? 16 : 20;

  return (
    <motion.span
      className={`swify-core swify-core--${state} swify-core--${size} ${className}`.trim()}
      style={{ width: dim, height: dim }}
      aria-hidden
      animate={
        state === "listening"
          ? { scale: [1, 1.04, 1] }
          : state === "success"
            ? { scale: [1, 1.06, 1] }
            : state === "error"
              ? { scale: [1, 0.97, 1] }
              : { scale: 1 }
      }
      transition={{
        duration: state === "thinking" ? 2 : 1.3,
        repeat: state === "listening" || state === "error" ? Infinity : 0,
        ease: "easeInOut",
      }}
    >
      <span className="swify-core__halo" />
      <span className="swify-core__gem">
        <span className="swify-core__fill" />
        <span className="swify-core__facet" />
      </span>
      <span className="swify-core__pin" />
    </motion.span>
  );
}
