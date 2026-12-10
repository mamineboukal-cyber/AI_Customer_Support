import { useId, useState } from "react";
import Icon from "./Icon";

// A small (i) button with an explanation. The text is the button's accessible
// description, so a screen reader reads it on focus; sighted users see it on hover,
// on keyboard focus or on tap. Escape, leaving or moving focus away hides it (WCAG 1.4.13).
export default function InfoTip({ label, children }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <span className="infotip" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button
        type="button"
        className="infotip__button"
        aria-label={label}
        aria-describedby={id}
        aria-expanded={open}
        onClick={() => setOpen(true)} // not a toggle: hovering has already opened it
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
      >
        <Icon name="info" size={16} />
      </button>
      <span role="tooltip" id={id} className="infotip__bubble" hidden={!open}>
        {children}
      </span>
    </span>
  );
}
