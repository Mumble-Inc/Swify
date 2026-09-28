import type { ReactNode } from "react";

type Variant = "ambient" | "floating" | "elevated" | "control" | "card" | "strong";

type Props = {
  children: ReactNode;
  variant?: Variant;
  className?: string;
  as?: "div" | "section" | "article";
};

const variantClass: Record<Variant, string> = {
  ambient: "glass-ambient",
  floating: "glass-floating",
  elevated: "glass-elevated",
  control: "glass-control",
  card: "glass-floating surface-glass-card",
  strong: "glass-floating neumorphic-raised",
};

export function GlassSurface({
  children,
  variant = "floating",
  className = "",
  as: Tag = "div",
}: Props) {
  return (
    <Tag className={`${variantClass[variant]} ${className}`.trim()}>{children}</Tag>
  );
}
