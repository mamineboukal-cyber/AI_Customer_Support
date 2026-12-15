import { useContext } from "react";
import { createPortal } from "react-dom";
import { TitleSlot } from "./TopBar";

// The page heading. Inside the layout it is shown
// in the top bar; a page rendered on its own (tests) keeps it in place.
export default function PageTitle({ children }) {
  const slot = useContext(TitleSlot);
  const heading = <h1 className="page__title">{children}</h1>;
  return slot ? createPortal(heading, slot) : heading;
}
