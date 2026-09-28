import { useEffect, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";

const STEPS = [
  {
    step: "Step 1 of 3",
    instruction: "Click the attachment button.",
    hot: "attach",
  },
  {
    step: "Step 2 of 3",
    instruction: "Choose the file you want to send.",
    hot: "file",
  },
  {
    step: "Step 3 of 3",
    instruction: "Check that the file is attached, then continue.",
    hot: "sent",
  },
] as const;

const REQUEST = "Help me attach a file to an email.";

type Props = {
  /** Larger treatment for the showcase section. */
  featured?: boolean;
};

/** Illustrative desktop only. It does not observe or operate a real computer. */
export function ProductStage({ featured = false }: Props) {
  const reduceMotion = useReducedMotion();
  const [index, setIndex] = useState(0);
  const current = STEPS[index];

  useEffect(() => {
    if (reduceMotion) return;
    const timer = window.setInterval(() => {
      setIndex((value) => (value + 1) % STEPS.length);
    }, 3400);
    return () => window.clearInterval(timer);
  }, [reduceMotion]);

  return (
    <div className={featured ? "m-stage m-stage--featured" : "m-stage"}>
      <p className="m-stage__request">{REQUEST}</p>
      <div className="m-stage__desk glass-floating" aria-hidden>
        <div className="m-stage__chrome">
          <span />
          <span />
          <span />
          <p>Mail</p>
        </div>
        <div className="m-stage__compose">
          <p>To · Sam</p>
          <p>Subject · The notes from today</p>
          <div className="m-stage__body" />
          <div className="m-stage__tools">
            <span
              className={
                current.hot === "attach" ? "m-stage__tool m-stage__tool--hot" : "m-stage__tool"
              }
            >
              Attach
            </span>
            <span
              className={
                current.hot === "file" ? "m-stage__tool m-stage__tool--hot" : "m-stage__tool"
              }
            >
              Notes.pdf
            </span>
            <span
              className={
                current.hot === "sent" ? "m-stage__tool m-stage__tool--hot" : "m-stage__tool"
              }
            >
              Attached
            </span>
          </div>
        </div>
      </div>
      <AnimatePresence mode="wait">
        <motion.div
          key={current.step}
          className="m-stage__card glass-elevated"
          initial={reduceMotion ? false : { opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={reduceMotion ? undefined : { opacity: 0, y: -6 }}
          transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
        >
          <p className="m-stage__step">{current.step}</p>
          <p className="m-stage__instruction">{current.instruction}</p>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
