import { BrandWatermark } from "./BrandWatermark";
import { Container } from "./Container";
import { LogoChip } from "./LogoChip";
import { PrimaryButton } from "./PrimaryButton";
import { GlassButton } from "./GlassButton";

const COLUMNS = [
  {
    title: "Product",
    links: [
      { label: "Features", href: "#learning" },
      { label: "How it works", href: "#how" },
      { label: "Tasks", href: "#tasks" },
    ],
  },
  {
    title: "Company",
    links: [
      { label: "About", href: "#top" },
      { label: "Contact", href: "#site-footer" },
    ],
  },
  {
    title: "Legal",
    links: [
      { label: "Privacy", href: "/privacy" },
      { label: "Terms", href: "/terms" },
    ],
  },
  {
    title: "Social",
    links: [] as { label: string; href: string }[],
  },
] as const;

export function SiteFooter() {
  const year = new Date().getFullYear();

  return (
    <footer id="site-footer" className="m-footer">
      <BrandWatermark />
      <Container>
        <div className="m-footer__grid">
          <div className="m-footer__brand">
            <LogoChip href="#top" />
            <p className="m-footer__tagline">
              The visual tutor that highlights what to do — and waits while you do it.
            </p>
            <div className="m-footer__cta">
              <PrimaryButton href="#site-footer">Get Swify</PrimaryButton>
              <GlassButton href="#how">Learn more</GlassButton>
            </div>
          </div>

          <div className="m-footer__links">
            {COLUMNS.map((col) => (
              <div key={col.title} className="m-footer__col">
                <h3 className="m-footer__col-title">{col.title}</h3>
                {col.links.length === 0 ? (
                  <p className="m-footer__meta-note">Not published yet.</p>
                ) : (
                  <ul className="m-footer__col-list">
                    {col.links.map((link) => (
                      <li key={link.label}>
                        <a href={link.href}>{link.label}</a>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="m-footer__meta">
          <p>© {year} Swify</p>
          <p className="m-footer__meta-note">Built for accessibility-first desktop guidance.</p>
        </div>
      </Container>
    </footer>
  );
}
