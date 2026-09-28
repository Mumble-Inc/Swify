import { GlassSurface } from "./GlassSurface";

type Props = {
  children: string;
  className?: string;
};

export function BadgeChip({ children, className = "" }: Props) {
  return (
    <GlassSurface variant="control" className={`m-badge ${className}`.trim()}>
      {children}
    </GlassSurface>
  );
}
