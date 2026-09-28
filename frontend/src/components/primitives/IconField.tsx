import type { ReactNode } from "react";

type Props = {
  children: ReactNode;
  className?: string;
};

export function IconField({ children, className = "" }: Props) {
  return (
    <div className={`glass-icon ${className}`.trim()} aria-hidden>
      {children}
    </div>
  );
}
