type Props = {
  href?: string;
};

/** Circular floating logo control (Space-style); glyph only at this size. */
export function LogoChip({ href = "#top" }: Props) {
  return (
    <a className="m-logo-chip" href={href} aria-label="Swify home">
      <span className="m-logo-chip__glyph" aria-hidden>
        s
      </span>
    </a>
  );
}
