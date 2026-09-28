import { useEffect } from "react";

import { PageShell } from "../components/primitives/PageShell";
import { SiteHeader } from "../components/primitives/SiteHeader";
import { Container } from "../components/primitives/Container";
import { Section } from "../components/primitives/Section";
import { SectionHeading } from "../components/primitives/SectionHeading";
import { BadgeChip } from "../components/primitives/BadgeChip";
import { PrimaryButton } from "../components/primitives/PrimaryButton";
import { GlassButton } from "../components/primitives/GlassButton";
import { FeatureItem } from "../components/primitives/FeatureItem";
import { SiteFooter } from "../components/primitives/SiteFooter";
import { GlassTabs } from "../components/primitives/GlassTabs";
import { GlassSurface } from "../components/primitives/GlassSurface";
import { FaqList } from "../components/marketing/FaqList";
import { ProductStage } from "../components/marketing/ProductStage";
import "../components/marketing/marketing-story.css";

const TABS = [
  { id: "home", label: "Home", href: "#top" },
  { id: "how", label: "How", href: "#how" },
  { id: "tasks", label: "Tasks", href: "#tasks" },
];

const FEATURES = [
  {
    title: "One instruction",
    body: "A single next step, not a manual.",
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden>
        <circle cx="12" cy="12" r="7" />
        <circle cx="12" cy="12" r="2.5" />
      </svg>
    ),
  },
  {
    title: "You stay in control",
    body: "Guidance waits. Swify never clicks or types for you.",
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden>
        <path d="M8 12h8M12 8v8" />
        <circle cx="12" cy="12" r="8" />
      </svg>
    ),
  },
  {
    title: "Then the next step",
    body: "The following instruction appears only after this one is verified.",
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden>
        <path d="M7 12l3 3 7-7" />
        <circle cx="12" cy="12" r="8" />
      </svg>
    ),
  },
];

const TASKS = [
  {
    label: "Everyday",
    chips: ["Send an email", "Find a downloaded file", "Print a document", "Join a video call"],
  },
  {
    label: "Web",
    chips: ["Search for information", "Fill out a form", "Navigate a website", "Book something online"],
  },
  {
    label: "Work and study",
    chips: ["Upload an assignment", "Open a document", "Share a file", "Find something in a web app"],
  },
];

const LEARNING = [
  "One instruction at a time",
  "A visible highlight",
  "Patient waiting",
  "Verified before continuing",
  "Plain language",
  "Less to hold in your head",
];

export function MarketingWindow() {
  useEffect(() => {
    document.title = "Swify — Learn Any Task on Screen";
  }, []);

  return (
    <PageShell theme="marketing">
      <SiteHeader />
      <main className="m-main">
        <section className="m-hero" id="top">
          <Container>
            <div className="m-hero__tabs anim-hero-rise anim-hero-rise--chip">
              <GlassTabs tabs={TABS} defaultId="how" />
            </div>
            <BadgeChip className="anim-hero-rise anim-hero-rise--chip">
              Visual tutor for your desktop
            </BadgeChip>
            <h1 className="m-hero__title anim-hero-rise anim-hero-rise--h1">
              Learn any task on screen
            </h1>
            <p className="m-hero__lead anim-hero-rise">
              Tell Swify what you want to do. It observes, guides, and verifies — while you
              perform every step yourself.
            </p>
            <div className="m-hero__actions anim-hero-rise">
              <PrimaryButton href="#cta">Get Swify</PrimaryButton>
              <GlassButton href="#how">How it works</GlassButton>
            </div>
            <div className="m-hero__stage anim-hero-rise">
              <ProductStage />
            </div>
          </Container>
        </section>

        <Section id="demo" tone="cool">
          <Container>
            <SectionHeading
              title="See what Swify does."
              lead="A request, one instruction, a highlighted control, then the next step. This preview is illustrative."
            />
            <ProductStage featured />
            <p className="m-flow">
              <span>You ask</span>
              <span>Swify points</span>
              <span>You act</span>
              <span>The next instruction</span>
            </p>
          </Container>
        </Section>

        <Section id="how">
          <Container>
            <SectionHeading
              title="Observe → guide → verify"
              lead="Three beats. You stay the one who acts."
            />
            <ol className="m-steps">
              <li>
                <span className="m-steps__index">01</span>
                <div>
                  <h3>Tell Swify what you need</h3>
                  <p>
                    Describe the goal the way you would ask a person. “Help me find my
                    downloaded files.” You do not need the technical name of the control.
                  </p>
                  <GlassSurface variant="floating" className="m-steps__chip">
                    Help me find my downloaded files.
                  </GlassSurface>
                </div>
              </li>
              <li>
                <span className="m-steps__index">02</span>
                <div>
                  <h3>Swify shows you where to go</h3>
                  <p>
                    One highlighted control. One short instruction. Not a list of everything
                    you might do later.
                  </p>
                </div>
              </li>
              <li>
                <span className="m-steps__index">03</span>
                <div>
                  <h3>You do it yourself</h3>
                  <p>
                    Swify waits, checks that the step happened, and only then continues. The
                    computer stays yours.
                  </p>
                </div>
              </li>
            </ol>
          </Container>
        </Section>

        <Section id="tasks" tone="warm">
          <Container>
            <SectionHeading
              title="From “How do I…?” to “I got it.”"
              lead="Examples of the kinds of goals Swify is meant to teach. Not a promise that every app is supported."
            />
            <div className="m-task-groups">
              {TASKS.map((group) => (
                <div key={group.label} className="m-task-group">
                  <h3>{group.label}</h3>
                  <div className="m-chips">
                    {group.chips.map((chip) => (
                      <span key={chip} className="m-chip glass-floating">
                        {chip}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </Container>
        </Section>

        <Section id="philosophy" tone="cool">
          <Container>
            <SectionHeading title="Swify teaches. It doesn’t take over." />
            <p className="m-prose">
              Swify is built around guided interaction. It shows the next step and waits. It
              does not finish the task in the background.
            </p>
            <div className="m-compare">
              <GlassSurface variant="ambient" className="m-compare__side">
                <p className="m-compare__kicker">Typical automation</p>
                <p className="m-compare__line">Do it for me.</p>
              </GlassSurface>
              <GlassSurface variant="elevated" className="m-compare__side">
                <p className="m-compare__kicker">Swify</p>
                <p className="m-compare__line">Show me how.</p>
              </GlassSurface>
            </div>
          </Container>
        </Section>

        <Section id="learning">
          <Container>
            <SectionHeading
              title="Technology should explain itself."
              lead="The interaction is small on purpose, so the task stays understandable."
            />
            <div className="m-float-notes">
              {LEARNING.map((note) => (
                <span key={note} className="m-chip glass-floating">
                  {note}
                </span>
              ))}
            </div>
            <div className="m-feature-grid">
              {FEATURES.map((feature) => (
                <FeatureItem key={feature.title} title={feature.title} icon={feature.icon}>
                  {feature.body}
                </FeatureItem>
              ))}
            </div>
          </Container>
        </Section>

        <Section id="access" tone="warm">
          <Container>
            <SectionHeading
              title="Made to make screens feel simpler."
              lead="A design goal, not a certification. Swify has not been tested against a formal accessibility standard."
            />
            <div className="m-float-notes">
              {[
                "Clear instructions",
                "Large visual targets",
                "Strong contrast",
                "Few distractions",
                "One action at a time",
                "Patient guidance",
              ].map((item) => (
                <span key={item} className="m-chip glass-ambient">
                  {item}
                </span>
              ))}
            </div>
          </Container>
        </Section>

        <Section id="family">
          <Container>
            <SectionHeading
              title="Help them without taking over."
              lead="A person can learn the task on their own computer. Someone nearby can point them to Swify instead of driving the machine for them."
            />
            <p className="m-prose">
              This is about independence. Swify does not offer remote control, and it does not
              complete the task on someone else’s behalf.
            </p>
          </Container>
        </Section>

        <Section id="privacy" tone="cool">
          <Container>
            <SectionHeading
              title="Your screen. Your actions. Your control."
              lead="Swify has to see the frontmost window to know what to highlight. Here is what this build actually does."
            />
            <ul className="m-privacy">
              <li>You perform every click and keystroke. Swify does not.</li>
              <li>
                It reads the frontmost window through macOS Accessibility so it can name the
                next control.
              </li>
              <li>
                A screen capture is used only when that view is not enough to identify the
                control.
              </li>
              <li>
                What is stored, and whether a frame is sent to a model, will be written down
                before launch. This page does not claim encryption, retention limits, or a
                certification.
              </li>
            </ul>
          </Container>
        </Section>

        <Section id="faq">
          <Container>
            <SectionHeading title="Questions" />
            <FaqList />
          </Container>
        </Section>

        <Section id="cta" tone="warm">
          <Container>
            <div className="m-finale">
              <h2>You don’t have to figure it out alone.</h2>
              <p>Tell Swify what you’re trying to do. We’ll show you the next step.</p>
              <div className="m-hero__actions">
                <PrimaryButton href="#site-footer">Get Swify</PrimaryButton>
                <GlassButton href="#how">Learn how it works</GlassButton>
              </div>
            </div>
          </Container>
        </Section>
      </main>
      <SiteFooter />
    </PageShell>
  );
}
