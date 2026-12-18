import STRINGS from "../strings";

function Parcel() {
  return (
    <svg className="parcel" aria-hidden="true" viewBox="0 0 210 165" fill="none">
      <circle cx="124" cy="87" r="73" fill="#ded1ff"/>
      <path d="M2 120 Q-4 57 99 104 T202 24" stroke="#966be6" strokeDasharray="4 5" strokeWidth="2"/>
      <g>
        <path d="M54 58l58-28 60 28-60 30z" fill="#b699fa"/>
        <path d="M54 58l58 30v57l-58-31z" fill="#8753e4"/>
        <path d="M172 58l-60 30v57l60-31z" fill="#6031bf"/>
        <path d="M77 47l14-7 60 29v22l-14 7V76z" fill="#f8f6ff"/>
        <path d="M65 96l21 11v6l-21-11z" fill="white"/>
        <circle cx="165" cy="111" r="20" fill="#0da999" stroke="white" strokeWidth="4"/>
        <path d="M157 110l6 6 10-12" stroke="white" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/>
      </g>
      <path d="M48 19l3 10 10 3-10 3-3 10-3-10-10-3 10-3z" fill="#ff8634"/>
    </svg>
  );
}

export function Topics({ onSend, topics = STRINGS.topics }) {
  return (
    <div className="topics">
      {topics.map(({ label, question, path, color }) => (
        <button type="button" key={label} onClick={() => onSend(question)}>
          <svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" fill="none"
            stroke={color} strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
            <path d={path} />
          </svg>
          {label}
        </button>
      ))}
    </div>
  );
}

export default function Welcome({ welcome, onSend }) {
  return (
    <div className="welcome">
      <div className="hero">
        <Parcel />
        <strong>{STRINGS.welcomeTitle}</strong>
        <h3 dir="auto">{welcome}</h3>
        <p>{STRINGS.intro}</p>
        <p>{STRINGS.languages}</p>
      </div>
      <Topics onSend={onSend} />
    </div>
  );
}
