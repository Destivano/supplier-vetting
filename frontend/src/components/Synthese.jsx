import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { ListeFaits, ListeSources, Pastille, Preuves, Raisons, Statut, TitreEtape, dateFr } from "./Resultat.jsx";

// Bandeau : projet de décision + nombre de points à examiner.
export function Bandeau({ ev }) {
  const p = ev.projet;
  if (!p) return null;
  const cls = { "Favorable": "fav", "Favorable avec réserves": "res", "À approfondir": "app", "Arrêté": "arr" }[p.libelle];
  return (
    <div className={`bandeau b-${cls}`}>
      <div className="bandeau-titre">
        <div>
          <div className="bandeau-libelle">Projet de décision</div>
          <div className="projet">{p.libelle}</div>
        </div>
        <div className="bandeau-points">
          <span><strong>{p.points.length}</strong> point(s) à examiner</span>
          <span><strong>{ev.points_restants.length}</strong> restant(s)</span>
        </div>
      </div>
      <ul>{p.phrases.map((x, i) => <li key={i}>{x}</li>)}</ul>
      <p className="petit">Le projet est calculé par des règles fixes (version {p.version_regles}). Vous décidez.
        <Link to={`/evaluations/${ev.id}/sources`}> Voir toutes les sources →</Link></p>
    </div>
  );
}

// Bouton « J'ai examiné » (+ commentaire facultatif) sur un point. Le statut ne change pas.
function PointExamen({ ev, point, onFait }) {
  const action = ev.actions.find((a) => a.type === "examen" && a.valeur && a.valeur.cle === point.cle);
  const [commentaire, setCommentaire] = useState("");
  const [ouvert, setOuvert] = useState(false);
  if (action) {
    return (
      <div className="point examine">
        <Pastille statut={point.type} /> {point.message}
        <div className="source-point">Source : <Preuves preuves={point.preuves} /></div>
        <div className="petit">✓ Examiné par {action.acheteur_id} le {dateFr(action.cree_le)}
          {action.commentaire && <> — « {action.commentaire} »</>}</div>
      </div>
    );
  }
  async function envoyer() {
    await api.examen(ev.id, { cle: point.cle, commentaire: commentaire || null });
    onFait();
  }
  return (
    <div className="point">
      <Pastille statut={point.type} /> {point.message}
      {point.regle && <span className="petit"> (règle {point.regle})</span>}
      <div className="source-point">Source : <Preuves preuves={point.preuves} /></div>
      {ev.projet && (ouvert ? (
        <div>
          <textarea placeholder="Commentaire (facultatif)" value={commentaire} onChange={(e) => setCommentaire(e.target.value)} />
          <button onClick={envoyer}>J'ai examiné</button>
        </div>
      ) : (
        <div><button className="secondaire" onClick={() => setOuvert(true)}>J'ai examiné…</button></div>
      ))}
    </div>
  );
}

function Tableau({ lignes }) {
  if (!lignes || lignes.length === 0) return null;
  return (
    <table className="tableau indicateurs">
      <colgroup><col className="c-nom" /><col /><col className="c-statut" /><col className="c-regle" /><col className="c-source" /></colgroup>
      <thead><tr><th>Indicateur</th><th>Valeur</th><th>Statut</th><th>Règle</th><th>Source</th></tr></thead>
      <tbody>
        {lignes.map((l, i) => (
          <tr key={i}>
            <td>{l.nom}</td>
            <td>{l.valeur}{l.source && <div className="petit">{l.source}</div>}</td>
            <td>{l.statut && <Statut statut={l.statut} alertes={l.alerte ? [1] : []} />}</td>
            <td className="petit">{l.regle}</td>
            <td className="col-source"><Preuves preuves={l.preuves} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function DetailsEtape({ r }) {
  const d = r.details || {};
  if (r.etape === 0 && d.entite && d.indicateurs) {
    return (
      <>
        <Tableau lignes={d.indicateurs} />
        {d.nb_faits_extraits > 0 && <p className="petit">{d.nb_faits_extraits} faits extraits par le LLM,
          {" "}{d.nb_citations_rejetees} rejetés par le vérificateur de citation</p>}
      </>
    );
  }
  if (r.etape === 0 && d.entite) {
    const e = d.entite;
    return (
      <dl className="entite">
        <dt>Entité retenue</dt><dd>{e.nom_legal} {e.numero && <>({(e.schema_id || "").toUpperCase()} {e.numero})</>}</dd>
        {e.adresse && <><dt>Adresse</dt><dd>{e.adresse}</dd></>}
        <dt>Site retenu</dt><dd>{e.site ? <a href={e.site} target="_blank" rel="noreferrer">{e.site}</a> : "aucun"}</dd>
        <dt>Niveau de preuve</dt><dd>{e.niveau_preuve || "aucun (pas de preuve officielle)"}</dd>
        {e.lei && <><dt>LEI (GLEIF)</dt><dd>{e.lei}</dd></>}
        {e.societe_mere && e.societe_mere.length > 0 && <><dt>Société mère</dt>
          <dd>{e.societe_mere.map((m) => `${m.nom} (${m.pays}, ${m.relation})`).join(" ; ")}</dd></>}
        {e.code_activite && <><dt>Code d'activité</dt><dd>{e.code_activite} {e.libelle_activite || ""}</dd></>}
        {d.nb_faits_extraits > 0 && <><dt>Citations</dt>
          <dd>{d.nb_faits_extraits} faits extraits par le LLM, {d.nb_citations_rejetees} rejetés par le vérificateur</dd></>}
      </dl>
    );
  }
  if (r.etape === 2) {
    return (
      <>
        <Tableau lignes={d.indicateurs} />
        <p className="petit">Liste UE du {d.date_liste} · {(d.noms_compares || []).length} nom(s) comparé(s) ·
          {" "}{d.perimetre}</p>
      </>
    );
  }
  return (
    <>
      <Tableau lignes={d.indicateurs} />
      {d.evenements && d.evenements.length > 0 && (
        <div className="bloc"><strong>Événements rattachés au fournisseur :</strong>
          <ul>{d.evenements.map((x, i) => <li key={i}>{x.type} · {x.date || "date inconnue"} · {x.raison}<Preuves preuves={x.preuves} /></li>)}</ul>
        </div>
      )}
      {d.evenements_groupe && d.evenements_groupe.length > 0 && (
        <div className="bloc"><strong>Événements visant le groupe (société mère) :</strong>
          <ul>{d.evenements_groupe.map((x, i) => <li key={i}>{x.type} · {x.date || "date inconnue"} · {x.raison}<Preuves preuves={x.preuves} /></li>)}</ul>
        </div>
      )}
      {d.non_rattaches && d.non_rattaches.length > 0 && (
        <details className="bloc"><summary>Articles non rattachés (homonymes possibles) : {d.non_rattaches.length}</summary>
          <ul>{d.non_rattaches.map((x, i) => <li key={i}>{x.titre || x.url} · {x.raison}<Preuves preuves={x.preuves} /></li>)}</ul>
        </details>
      )}
      {d.ecartes && d.ecartes.length > 0 && (
        <details className="bloc"><summary>Articles écartés : {d.ecartes.length}</summary>
          <ul>{d.ecartes.map((x, i) => <li key={i}>{x.titre || x.url} · {x.raison}<Preuves preuves={x.preuves} /></li>)}</ul>
        </details>
      )}
    </>
  );
}

export function CarteEtape({ ev, r, onFait }) {
  const points = ((ev.projet && ev.projet.points) || []).filter((p) => p.etape === r.etape);
  const enCours = (ev.progression || {})[r.etape] === "en cours";
  return (
    <div className={enCours ? "carte carte-etape en-cours" : "carte carte-etape"}>
      <div className="carte-entete">
        <TitreEtape n={r.etape} />
        <div className="carte-statut">
          <Statut statut={r.statut} alertes={r.alertes} />
          <span className="petit">règle {r.regle}{r.duree_ms != null && ` · ${(r.duree_ms / 1000).toFixed(1)} s`}</span>
        </div>
      </div>
      {points.map((p) => <PointExamen key={p.cle} ev={ev} point={p} onFait={onFait} />)}
      {!ev.projet && r.alertes.map((a) => <div key={a.code} className="point"><Pastille statut="À EXAMINER" /> {a.message}
        <div className="source-point">Source : <Preuves preuves={a.preuves} /></div></div>)}
      <Raisons r={r} />
      <DetailsEtape r={r} />
      <ListeFaits faits={r.faits} />
      <ListeSources sources={r.sources} />
    </div>
  );
}

const PROJETS = ["Favorable", "Favorable avec réserves", "À approfondir", "Arrêté"];

// Décision : Valider / Refuser / Modifier (commentaire facultatif). Tout va dans actions_acheteur.
export function Decision({ ev, onFait }) {
  const [mode, setMode] = useState(null);
  const [commentaire, setCommentaire] = useState("");
  const [autre, setAutre] = useState("");
  const [condition, setCondition] = useState("");
  const [erreur, setErreur] = useState(null);
  const decisions = ev.actions.filter((a) => a.type === "decision");
  const derniere = decisions[decisions.length - 1];

  async function envoyer(decision) {
    setErreur(null);
    try {
      await api.decision(ev.id, {
        decision, commentaire: commentaire || null,
        decision_modifiee: decision === "modifier" ? autre || null : null,
        condition: decision === "modifier" ? condition || null : null,
      });
      setMode(null);
      onFait();
    } catch (e) { setErreur(e.message); }
  }

  if (!ev.projet) return null;
  return (
    <div className="carte decision">
      <h3>Votre décision</h3>
      {derniere && (
        <p className="decision-prise">
          Décision enregistrée le {dateFr(derniere.cree_le)} : <strong>{derniere.valeur.decision}</strong>
          {derniere.valeur.decision_modifiee && <> → {derniere.valeur.decision_modifiee}</>}
          {derniere.valeur.condition && <> · condition : {derniere.valeur.condition}</>}
          {derniere.commentaire && <> · « {derniere.commentaire} »</>} (projet proposé : {derniere.valeur.projet_propose})
        </p>
      )}
      {!ev.valider_possible && ev.projet.libelle !== "Arrêté" && (
        <p className="petit">« Valider » reste grisé tant qu'un point n'est pas examiné ({ev.points_restants.length} restant(s)).</p>
      )}
      {ev.projet.libelle === "Arrêté" && <p className="petit">Projet « Arrêté » : pas de bouton « Valider ».</p>}
      <div className="boutons">
        {ev.projet.libelle !== "Arrêté" && (
          <button disabled={!ev.valider_possible} onClick={() => envoyer("valider")}>Valider « {ev.projet.libelle} »</button>
        )}
        <button className="secondaire" onClick={() => envoyer("refuser")}>Refuser</button>
        <button className="secondaire" onClick={() => setMode(mode === "modifier" ? null : "modifier")}>Modifier…</button>
      </div>
      {mode === "modifier" && (
        <div className="formulaire-inline">
          <label>Autre décision
            <select value={autre} onChange={(e) => setAutre(e.target.value)}>
              <option value="">(garder le projet)</option>
              {PROJETS.filter((p) => p !== ev.projet.libelle).map((p) => <option key={p}>{p}</option>)}
            </select>
          </label>
          <label>Condition
            <input value={condition} onChange={(e) => setCondition(e.target.value)} placeholder="ex. commande limitée à 50 000 €" />
          </label>
          <button disabled={!autre && !condition} onClick={() => envoyer("modifier")}>Enregistrer la modification</button>
        </div>
      )}
      <textarea placeholder="Commentaire (facultatif)" value={commentaire} onChange={(e) => setCommentaire(e.target.value)} />
      {erreur && <p className="erreur">{erreur}</p>}
    </div>
  );
}

export function Mesures({ ev }) {
  const m = ev.mesures;
  if (!m || !ev.projet) return null;
  return (
    <dl className="mesures">
      <div><dt>Durée</dt><dd>{m.duree_totale_s != null ? `${Math.round(m.duree_totale_s)} s` : "—"}</dd></div>
      <div><dt>Appels LLM</dt><dd>{m.appels_llm}</dd></div>
      <div><dt>Jetons (entrée / sortie)</dt><dd>{m.jetons_entree.toLocaleString("fr-FR")} / {m.jetons_sortie.toLocaleString("fr-FR")}</dd></div>
      <div><dt>Coût estimé</dt><dd>{m.cout_estime_usd.toFixed(4)} $</dd></div>
    </dl>
  );
}
