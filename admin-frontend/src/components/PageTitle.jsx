import { useEffect } from "react";
import STRINGS from "../strings";

// The page heading, also used as the browser tab title.
export default function PageTitle({ children }) {
  useEffect(() => {
    document.title = STRINGS.documentTitle(children);
  }, [children]);
  return <h1 className="page__title">{children}</h1>;
}
