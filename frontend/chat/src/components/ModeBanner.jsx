import STRINGS from "../strings";

// Tells the customer who answers next; nothing in bot mode. It is a status
// region, so a screen reader announces it. It never says that someone is online
// right now.
export default function ModeBanner({ mode, notice = STRINGS.waitingNotice }) {
  if (mode !== "waiting_human" && mode !== "human") return null;
  return (
    <div role="status" className="mode-banner" data-mode={mode}>
      {mode === "waiting_human" ? (
        <>
          <strong>{STRINGS.waitingTitle}</strong>
          <p>{notice}</p>
        </>
      ) : (
        <strong>{STRINGS.humanTitle}</strong>
      )}
    </div>
  );
}
