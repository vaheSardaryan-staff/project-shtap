import { useEffect } from "react";
import type { Lang } from "../api/types";

/**
 * The tab title and the document language of one page. `lang` on <html> tells screen readers which voice to
 * use and browsers which language to offer to translate from; index.html can only guess "en". Both go back to
 * what they were when the page closes.
 */
export function usePageMeta(title: string, lang: Lang = "en"): void {
  useEffect(() => {
    const before = { title: document.title, lang: document.documentElement.lang };
    document.title = title;
    document.documentElement.lang = lang;
    return () => {
      document.title = before.title;
      document.documentElement.lang = before.lang;
    };
  }, [title, lang]);
}
