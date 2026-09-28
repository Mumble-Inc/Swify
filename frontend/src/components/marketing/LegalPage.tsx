import { useEffect } from "react";

import { Container } from "../primitives/Container";
import { PageShell } from "../primitives/PageShell";
import { PrimaryButton } from "../primitives/PrimaryButton";
import "./marketing-story.css";

type Page = "privacy" | "terms";

const COPY: Record<
  Page,
  { title: string; description: string; blocks: { heading: string; body: string }[] }
> = {
  privacy: {
    title: "Privacy — Swify",
    description:
      "What this build of Swify actually processes: the frontmost window, an optional screenshot, and the goal you type. No accounts.",
    blocks: [
      {
        heading: "What this page is",
        body: "This note describes the behavior in this repository. It is not a certification, and it is not legal advice. Items in brackets are not known yet.",
      },
      {
        heading: "Accounts",
        body: "This build has no accounts, passwords, or payments. There is no login.",
      },
      {
        heading: "On your Mac",
        body: "The desktop app reads the frontmost window through macOS Accessibility so it can point at the next control. That reading stays in the tutoring process, which runs on the same computer. A screenshot file is written under the frames directory only when Accessibility cannot describe the window.",
      },
      {
        heading: "Sent to a model",
        body: "If an OpenRouter API key is configured, a goal that is not a simple browser search may be sent to that provider, and a screenshot may be sent when Accessibility is not enough. If no key is configured, those model calls are skipped. This repository does not claim that frames are stored by the provider, or for how long.",
      },
      {
        heading: "Kept by Swify",
        body: "Lesson state, including the goal you typed, is held in memory until the tutoring process exits. There is no database in this build and no published retention period. Logs may include error types and control labels the planner could not match. They are not supposed to include API keys, and this build does not add analytics cookies.",
      },
      {
        heading: "Not stated here",
        body: "[Legal entity], [contact email], and [how to ask for deletion] are not in the repository. Do not treat silence as a promise that data is never stored.",
      },
    ],
  },
  terms: {
    title: "Terms — Swify",
    description:
      "Swify shows the next step and waits. It does not guarantee every task, and it does not operate the computer for you.",
    blocks: [
      {
        heading: "What this page is",
        body: "These terms describe how to use this build. They are not legal advice. [Legal entity], [contact email], and [governing law] are not in the repository and are left blank on purpose.",
      },
      {
        heading: "The product",
        body: "Swify highlights a control and gives one instruction. You perform the action. Swify does not click or type for you. Not every app, site, or task can be completed.",
      },
      {
        heading: "Your responsibility",
        body: "You choose the goal and you confirm what happens on screen. Guidance can be wrong. Do not rely on it for emergencies, legal decisions, or anything you are not willing to check yourself.",
      },
      {
        heading: "Acceptable use",
        body: "Do not use Swify to break the law, to attack systems you do not control, or to overload the tutoring process. Do not send it goals whose purpose is abuse.",
      },
      {
        heading: "Accounts",
        body: "This build has no accounts to suspend. If accounts are added later, you keep access to them private.",
      },
      {
        heading: "Guidance",
        body: "Instructions can be wrong, incomplete, or impossible in the app in front of you. A model, when one is configured, is a third party. Swify does not promise that a task will finish.",
      },
      {
        heading: "Availability and changes",
        body: "The software can fail, change, or stop. There is no uptime promise in this repository.",
      },
      {
        heading: "Intellectual property",
        body: "The Swify name and this software stay with the people who ship it. That sentence is not a registration, a license grant, or a claim on the goals you type.",
      },
      {
        heading: "Limits",
        body: "To the extent a later law allows, the people who ship Swify are not liable for what you do after following guidance. [Governing law] and [liability cap] are unset. This is not a finished legal agreement. Questions go to [contact email].",
      },
    ],
  },
};

export function LegalPage({ page }: { page: Page }) {
  const doc = COPY[page];

  useEffect(() => {
    document.title = doc.title;
  }, [doc.title]);

  return (
    <PageShell theme="marketing">
      <main className="m-main">
        <section className="m-section">
          <Container>
            <p className="m-section-lead">
              <a href="/?window=marketing">Swify</a>
            </p>
            <h1 className="m-section-heading">{page === "privacy" ? "Privacy" : "Terms"}</h1>
            <div className="m-legal">
            <p className="m-prose">{doc.description}</p>
            {doc.blocks.map((block) => (
              <section key={block.heading}>
                <h2>{block.heading}</h2>
                <p className="m-prose">{block.body}</p>
              </section>
            ))}
            </div>
            <PrimaryButton href="/?window=marketing">Back</PrimaryButton>
          </Container>
        </section>
      </main>
    </PageShell>
  );
}
