import { useState } from "react";

const QUESTIONS = [
  {
    q: "What is Swify?",
    a: "Swify is a visual tutor for your Mac. You describe what you want to do. It highlights the next control, gives one short instruction, and waits while you do it.",
  },
  {
    q: "Does Swify control my computer?",
    a: "No. Swify teaches the step. You perform it.",
  },
  {
    q: "Can Swify click or type for me?",
    a: "No. Swify never clicks, types, or drives the computer for you.",
  },
  {
    q: "What kinds of tasks can I use Swify for?",
    a: "The aim is everyday computer tasks you can describe in plain language, such as finding a download or using a browser. Those are examples of intent, not a guarantee that every app or site is supported.",
  },
  {
    q: "Does Swify work with websites?",
    a: "It can guide what it can see in the frontmost window, including a browser. A browser search is part of the current flow. Not every website is guaranteed.",
  },
  {
    q: "Who is Swify designed for?",
    a: "Anyone learning a task on their own Mac. A family member can sit with someone and let Swify show the next step, instead of taking over the computer.",
  },
  {
    q: "Does Swify store what is on my screen?",
    a: "Swify reads the frontmost window so it can point at the next control. If that view is not enough, it can capture the screen. What is kept, and for how long, will be documented before launch.",
  },
  {
    q: "What devices does Swify support?",
    a: "This build is for macOS. Windows and Linux are not supported yet.",
  },
] as const;

export function FaqList() {
  const [open, setOpen] = useState<number | null>(0);

  return (
    <div className="m-faq">
      {QUESTIONS.map((item, index) => {
        const expanded = open === index;
        return (
          <div key={item.q} className="m-faq__item">
            <button
              type="button"
              className="m-faq__question"
              aria-expanded={expanded}
              onClick={() => setOpen(expanded ? null : index)}
            >
              <span>{item.q}</span>
              <span className="m-faq__mark" aria-hidden>
                {expanded ? "–" : "+"}
              </span>
            </button>
            {expanded ? <p className="m-faq__answer">{item.a}</p> : null}
          </div>
        );
      })}
    </div>
  );
}
