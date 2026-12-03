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

function LiensPreuve({ p }) {
  return (
    <span className="liens-preuve" title={p.citation ? `« ${p.citation} »` : p.champ_json ? `champ ${p.champ_json}` : p.url}>
      {p.ouvrir && <a href={p.ouvrir} target="_blank" rel="noreferrer">Ouvrir ↗</a>}
      {p.source_cache_id && (
        <a href={lienCopie(p)} target="_blank" rel="noreferrer">Copie du {jourFr(p.recupere_le)}</a>
      )}
    </span>
  );
}

// Ce qui distingue une preuve des autres de la même ligne : son libellé s'il est unique, sinon le
// début de sa citation (ex. « certified GSE… »), sinon le champ JSON.
function etiquette(p, preuves) {
  const libelleUnique = p.libelle && preuves.filter((x) => x.libelle === p.libelle).length === 1;
  if (libelleUnique) return p.libelle;
  if (p.citation) return `« ${p.citation.length > 42 ? p.citation.slice(0, 42) + "…" : p.citation} »`;
  return p.champ_json || p.libelle || "source";
}

// Colonne « Source » : « Ouvrir ↗ » (page d'origine surlignée ou page officielle) et « Copie du
// jj/mm/aaaa » (la copie enregistrée, qui fait foi). Plus de deux preuves : liste dépliable.
export function Preuves({ preuves }) {
  if (!preuves || preuves.length === 0) return <span className="vide">—</span>;
  if (preuves.length === 1) return <LiensPreuve p={preuves[0]} />;
  const liste = (
    <ul className="liste-preuves">
      {preuves.map((p, i) => (
        <li key={i}><span className="etiquette">{etiquette(p, preuves)}</span><LiensPreuve p={p} /></li>
      ))}
    </ul>
  );
  if (preuves.length === 2) return liste;
  return (
    <details className="preuves-repliees">
      <summary>{preuves.length} preuves</summary>
      {liste}
    </details>
  );
}

// « INFORMATION INSUFFISANTE » → « Information insuffisante » (affichage seulement).
export function libelleStatut(statut) {
  const s = (statut || "").toLowerCase();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function Pastille({ statut }) {
  const cls = (statut || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\s+/g, "-");
  return <span className={`statut s-${cls}`}>{libelleStatut(statut)}</span>;
}

export function Statut({ statut, alertes }) {
  return (
    <span className="statuts">
      <Pastille statut={statut} />
      {alertes && alertes.length > 0 && <Pastille statut="À EXAMINER" />}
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
      <table className="tableau tableau-secondaire">
        <colgroup><col className="c-champ" /><col className="c-valeur" /><col /><col className="c-source" /></colgroup>
        <thead><tr><th>Champ</th><th>Valeur</th><th>Citation exacte</th><th>Source</th></tr></thead>
        <tbody>
          {faits.map((f, i) => (
            <tr key={i}>
              <td><code>{f.champ}</code></td>
              <td>{f.valeur}</td>
              <td className="citation">« {f.passage || f.citation} »<div className="petit">{domaineDe(f.url)} · {dateFr(f.recupere_le)}</div></td>
              <td><Preuves preuves={f.preuve ? [f.preuve] : []} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

export function domaineDe(url) {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url || "—"; }
}

export function ListeSources({ sources }) {
  if (!sources || sources.length === 0) return null;
  return (
    <details className="bloc">
      <summary>Sources consultées ({sources.length})</summary>
      <table className="tableau tableau-secondaire">
        <colgroup><col /><col className="c-domaine" /><col className="c-date" /><col className="c-source" /></colgroup>
        <thead><tr><th>Source</th><th>Adresse</th><th>Récupérée le</th><th>Copie</th></tr></thead>
        <tbody>
          {sources.map((x, i) => (
            <tr key={i} className={x.erreur ? "en-panne" : ""}>
              <td>{x.nom}</td>
              <td>{x.url ? <a href={x.url} target="_blank" rel="noreferrer" title={x.url}>{domaineDe(x.url)}</a> : "—"}</td>
              <td>{x.erreur ? <strong>indisponible ({x.erreur})</strong> : dateFr(x.recupere_le)}
                {x.perimee && <div className="petit">ancienne réponse : la source ne répond plus</div>}</td>
              <td>{x.source_cache_id ? <a href={`/contenu/${x.source_cache_id}`} target="_blank" rel="noreferrer">Voir la copie</a> : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

export function TitreEtape({ n }) {
  return <h3>Étape {n} · {NOMS_ETAPES[n]}</h3>;
}
