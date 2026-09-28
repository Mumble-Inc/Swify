import { GlassSurface } from "./GlassSurface";
import { PrimaryButton } from "./PrimaryButton";
import { GlassButton } from "./GlassButton";

type Props = {
  title: string;
  primaryLabel: string;
  secondaryLabel?: string;
};

export function CtaBlock({ title, primaryLabel, secondaryLabel }: Props) {
  return (
    <GlassSurface variant="strong" className="m-cta-block">
      <h2 className="m-cta-block__title">{title}</h2>
      <div className="m-cta-block__actions">
        <PrimaryButton href="#cta">{primaryLabel}</PrimaryButton>
        {secondaryLabel ? (
          <GlassButton href="#how">{secondaryLabel}</GlassButton>
        ) : null}
      </div>
    </GlassSurface>
  );
}
