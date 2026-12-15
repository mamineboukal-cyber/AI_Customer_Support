import Icon from "./Icon";

// What a list shows when it has nothing: a small icon, an optional title, the text.
export default function EmptyState({ icon = "inbox", title, children }) {
  return (
    <div className="empty">
      <span className="empty__icon"><Icon name={icon} size={22} /></span>
      {title && <h3>{title}</h3>}
      {children}
    </div>
  );
}
