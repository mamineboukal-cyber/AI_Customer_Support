import { useContext, useEffect } from "react";
import { createPortal } from "react-dom";
import STRINGS from "../strings";
import { TitleSlot } from "./TopBar";

// The page heading, also used as the browser tab title. Inside the layout it is shown
// in the top bar; a page rendered on its own (tests) keeps it in place.
export default function PageTitle({ children }) {
  const slot = useContext(TitleSlot);
  useEffect(() => {
    document.title = STRINGS.documentTitle(children);
  }, [children]);
  const heading = <h1 className="page__title">{children}</h1>;
  return slot ? createPortal(heading, slot) : heading;
}
