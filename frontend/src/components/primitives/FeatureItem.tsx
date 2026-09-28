import type { ReactNode } from "react";

import { GlassSurface } from "./GlassSurface";
import { IconField } from "./IconField";

type Props = {
  title: string;
  children: string;
  icon: ReactNode;
};

export function FeatureItem({ title, children, icon }: Props) {
  return (
    <GlassSurface variant="floating" as="article" className="m-feature-item">
      <div className="m-feature-item__head">
        <IconField className="m-feature-item__icon">{icon}</IconField>
        <h3 className="m-feature-item__title">{title}</h3>
      </div>
      <p className="m-feature-item__text">{children}</p>
    </GlassSurface>
  );
}
