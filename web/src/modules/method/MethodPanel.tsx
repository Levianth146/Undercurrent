import { useEffect, useState } from "react";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { DisclaimerFooter } from "../../components/DisclaimerFooter";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import viMd from "../../../content/method.vi.md?raw";
import enMd from "../../../content/method.en.md?raw";

export function MethodPanel({ lang }: { lang: Lang }) {
  const [text, setText] = useState("");
  useEffect(() => {
    setText(lang === "en" ? enMd : viMd);
  }, [lang]);
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <PanelTitleStrip lang={lang} title={t(lang, "method.title")} descKey="panel.desc.method" quality="OK" />
      <pre
        style={{
          padding: 12,
          margin: 0,
          whiteSpace: "pre-wrap",
          fontFamily: "var(--font-ui)",
          flex: 1,
          overflow: "auto",
        }}
      >
        {text}
      </pre>
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
