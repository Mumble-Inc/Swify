import type { ReactNode } from "react";

type Props = {
  children: ReactNode;
  id?: string;
  tight?: boolean;
  tone?: "cool" | "warm";
};

export function Section({ children, id, tight, tone }: Props) {
  return (
    <section
      id={id}
      data-tone={tone}
      className={tight ? "m-section m-section--tight" : "m-section"}
    >
      {children}
    </section>
  );
}
