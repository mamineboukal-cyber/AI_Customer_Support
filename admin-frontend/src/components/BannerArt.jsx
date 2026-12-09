// The Home banner's drawing: two chat bubbles (a customer question and the bot's
// reply) over an eight-point star outline. Decorative only; colours come from the
// tokens in styles.css (white is the banner text colour, currentColor).
export default function BannerArt() {
  return (
    <svg className="banner__art" viewBox="0 0 240 132" width="240" height="132" aria-hidden="true" focusable="false">
      <g fill="none" stroke="currentColor" strokeOpacity="0.22" strokeWidth="1.5">
        <rect x="150" y="12" width="78" height="78" rx="4" />
        <rect x="150" y="12" width="78" height="78" rx="4" transform="rotate(45 189 51)" />
        <circle cx="189" cy="51" r="18" />
      </g>
      <g>
        <path d="M24 30h106a12 12 0 0 1 12 12v26a12 12 0 0 1-12 12H62l-16 14v-14H24a12 12 0 0 1-12-12V42a12 12 0 0 1 12-12z" fill="currentColor" />
        <circle cx="54" cy="55" r="5" fill="var(--c-blue-600)" />
        <circle cx="77" cy="55" r="5" fill="var(--c-blue-600)" fillOpacity="0.65" />
        <circle cx="100" cy="55" r="5" fill="var(--c-blue-600)" fillOpacity="0.35" />
      </g>
      <g>
        <path d="M112 72h96a10 10 0 0 1 10 10v20a10 10 0 0 1-10 10h-12v12l-14-12h-70a10 10 0 0 1-10-10V82a10 10 0 0 1 10-10z" fill="var(--c-focus-on-dark)" />
        <rect x="124" y="84" width="70" height="6" rx="3" fill="var(--c-navy-900)" fillOpacity="0.55" />
        <rect x="124" y="96" width="46" height="6" rx="3" fill="var(--c-navy-900)" fillOpacity="0.35" />
      </g>
      <g fill="currentColor">
        <circle cx="140" cy="20" r="2.5" fillOpacity="0.7" />
        <circle cx="16" cy="108" r="2" fillOpacity="0.5" />
        <circle cx="232" cy="118" r="2" fillOpacity="0.5" />
      </g>
    </svg>
  );
}
