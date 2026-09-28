import { GlassSurface } from "./GlassSurface";

type Props = {
  title: string;
  children: string;
};

export function Card({ title, children }: Props) {
  return (
    <GlassSurface variant="card" className="m-card">
      <h3 className="m-card__title">{title}</h3>
      <p className="m-card__body">{children}</p>
    </GlassSurface>
  );
}
