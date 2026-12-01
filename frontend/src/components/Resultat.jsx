// Affichage d'un ResultatEtape : statut, règle, raisons, ce qui manque, faits et sources.
import { NOMS_ETAPES } from "./Frise.jsx";

export function dateFr(d) {
  if (!d) return "—";
  return new Date(d).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });
}

export function Statut({ statut, alertes }) {
  const cls = (statut || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, "-");
  return (
    <span className="statuts">
      <span className={`statut s-${cls}`}>{statut}</span>
      {alertes && alertes.length > 0 && <span className="statut s-a-examiner">À EXAMINER</span>}
    </span>
  );
}

export function Raisons({ r }) {
  return (
    <>
      {r.raisons && r.raisons.length > 0 && (
        <ul className="raisons">{r.raisons.map((x, i) => <li key={i}>{x}</li>)}</ul>
      )}
      {r.manque && r.manque.length > 0 && (
        <div className="manque"><strong>Ce qui manque :</strong>
          <ul>{r.manque.map((x, i) => <li key={i}>{x}</li>)}</ul>
        </div>
      )}
    </>
  );
}

export function ListeFaits({ faits }) {
  if (!faits || faits.length === 0) return null;
  return (
    <details className="bloc">
      <summary>Faits lus sur le web, avec leur citation exacte ({faits.length})</summary>
      <ul className="faits">
        {faits.map((f, i) => (
          <li key={i}>
            <strong>{f.champ}</strong> = « {f.valeur} »
            <blockquote>« {f.citation} »</blockquote>
            <span className="petit">
              <a href={f.url} target="_blank" rel="noreferrer">{f.url}</a> · récupéré le {dateFr(f.recupere_le)}
              {f.source_cache_id && <> · <a href={`/contenu/${f.source_cache_id}`} target="_blank" rel="noreferrer">contenu enregistré</a></>}
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}

export function ListeSources({ sources }) {
  if (!sources || sources.length === 0) return null;
  return (
    <details className="bloc">
      <summary>Sources consultées ({sources.length})</summary>
      <ul className="sources">
        {sources.map((s, i) => (
          <li key={i} className={s.erreur ? "en-panne" : ""}>
            {s.nom}{" · "}
            {s.url ? <a href={s.url} target="_blank" rel="noreferrer">{s.url.length > 90 ? s.url.slice(0, 90) + "…" : s.url}</a> : "—"}
            {" · "}{s.erreur ? <strong>indisponible ({s.erreur})</strong> : <>récupéré le {dateFr(s.recupere_le)}</>}
            {s.perimee && <strong> (ancienne réponse : la source ne répond plus)</strong>}
            {s.source_cache_id && <> · <a href={`/contenu/${s.source_cache_id}`} target="_blank" rel="noreferrer">contenu enregistré</a></>}
          </li>
        ))}
      </ul>
    </details>
  );
}

export function TitreEtape({ n }) {
  return <h3>Étape {n} · {NOMS_ETAPES[n]}</h3>;
}
