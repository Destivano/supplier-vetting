// Affichage d'un ResultatEtape : statut, règle, raisons, ce qui manque, faits et sources.
import { NOMS_ETAPES } from "./Frise.jsx";

export function dateFr(d) {
  if (!d) return "—";
  return new Date(d).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });
}

export function jourFr(d) {
  return d ? new Date(d).toLocaleDateString("fr-FR") : "";
}

// Lien vers la copie enregistrée, surlignée à la phrase citée ou au champ JSON.
export function lienCopie(p) {
  const q = new URLSearchParams();
  if (p.citation) q.set("citation", p.citation);
  if (p.champ_json) q.set("champ", p.champ_json);
  const suite = q.toString();
  return `/contenu/${p.source_cache_id}` + (suite ? `?${suite}` : "");
}

// Colonne « Source » : pour chaque preuve, « Ouvrir ↗ » (page d'origine surlignée ou page officielle)
// et « Copie du jj/mm/aaaa » (la copie enregistrée, qui fait foi).
export function Preuves({ preuves }) {
  if (!preuves || preuves.length === 0) return <span className="petit">—</span>;
  return (
    <div className="preuves">
      {preuves.map((p, i) => (
        <div key={i} title={p.citation ? `« ${p.citation} »` : p.champ_json ? `champ ${p.champ_json}` : p.url}>
          {p.libelle && preuves.length > 1 && <span className="petit">{p.libelle} : </span>}
          {p.ouvrir && <a href={p.ouvrir} target="_blank" rel="noreferrer">Ouvrir ↗</a>}
          {p.ouvrir && p.source_cache_id && " · "}
          {p.source_cache_id && (
            <a href={lienCopie(p)} target="_blank" rel="noreferrer">Copie du {jourFr(p.recupere_le)}</a>
          )}
        </div>
      ))}
    </div>
  );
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
            <blockquote>« {f.passage || f.citation} »</blockquote>
            <span className="petit">
              {f.url} · récupéré le {dateFr(f.recupere_le)}
              <Preuves preuves={f.preuve ? [f.preuve] : []} />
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
