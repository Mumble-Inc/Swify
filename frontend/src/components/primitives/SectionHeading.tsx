type Props = {
  title: string;
  lead?: string;
};

export function SectionHeading({ title, lead }: Props) {
  return (
    <header>
      <h2 className="m-section-heading">{title}</h2>
      {lead ? <p className="m-section-lead">{lead}</p> : null}
    </header>
  );
}
