import { useEffect, type ReactNode } from "react";

import { AmbientBackground } from "./AmbientBackground";
import "./primitives.css";

type Props = {
  children: ReactNode;
  theme?: "marketing" | "product";
};

const SATOSHI_HREF =
  "https://api.fontshare.com/v2/css?f[]=satoshi@700,800,900&display=swap";

export function PageShell({ children, theme = "marketing" }: Props) {
  useEffect(() => {
    if (theme !== "marketing") return;
    document.documentElement.setAttribute("data-theme", "marketing");
    const linkId = "swify-font-satoshi";
    if (!document.getElementById(linkId)) {
      const link = document.createElement("link");
      link.id = linkId;
      link.rel = "stylesheet";
      link.href = SATOSHI_HREF;
      document.head.appendChild(link);
    }
    return () => {
      document.documentElement.removeAttribute("data-theme");
    };
  }, [theme]);

  return (
    <>
      <AmbientBackground />
      <div className="m-page m-page__stack">{children}</div>
    </>
  );
}
