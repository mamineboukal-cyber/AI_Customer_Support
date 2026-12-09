import STRINGS from "../strings";
import PageTitle from "../components/PageTitle";

export default function ComingSoonPage({ title }) {
  return (
    <>
      <PageTitle>{title}</PageTitle>
      <section className="card card--center">
        <h2 className="card__title">{STRINGS.comingSoon}</h2>
        <p className="muted">{STRINGS.comingSoonText}</p>
      </section>
    </>
  );
}
