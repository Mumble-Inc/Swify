import { Container } from "./Container";
import { GlassButton } from "./GlassButton";
import { PrimaryButton } from "./PrimaryButton";
import { Wordmark } from "./Wordmark";

export function SiteHeader() {
  return (
    <header className="m-header">
      <div className="m-header__fade" aria-hidden />
      <Container className="m-header__bar">
        <a className="m-header__logo" href="#top">
          <Wordmark />
        </a>
        <div className="m-header__actions">
          <GlassButton reflective href="#learning" className="m-header__learn">
            Learn more
          </GlassButton>
          <PrimaryButton href="#site-footer" className="m-header__download">
            Get Swify
          </PrimaryButton>
          <GlassButton reflective href="#site-footer" className="m-header__menu">
            <span className="m-header__menu-icon" aria-hidden>
              <span />
              <span />
            </span>
            Menu
          </GlassButton>
        </div>
      </Container>
    </header>
  );
}
