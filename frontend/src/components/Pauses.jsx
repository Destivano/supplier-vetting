import { useState } from "react";
import { api } from "../api.js";
import { Preuves, Raisons, ListeSources } from "./Resultat.jsx";

// Écrans de pause : seulement trois cas (étape 0 AMBIGU, étape 1 procédure collective,
// étape 2 correspondance de sanction).

export function PauseIdentification({ ev, onFait }) {
  const r0 = ev.resultats[0];
  const candidats = r0.details.candidats || [];
  const [choix, setChoix] = useState(null);
  const [commentaire, setCommentaire] = useState("");
  const [erreur, setErreur] = useState(null);

  async function envoyer() {
    try {
      await api.choix(ev.id, { type: "identification", candidat: choix, commentaire: commentaire || null });
      onFait();
    } catch (e) { setErreur(e.message); }
  }

  return (
    <div className="pause">
      <h2>Pause · Étape 0 : plusieurs entreprises possibles</h2>
      <p><strong>AMBIGU</strong> (règle {r0.regle}). Choisissez l'entreprise que vous voulez évaluer.</p>
      <Raisons r={r0} />
      <table className="tableau">
        <thead><tr><th></th><th>Niveau de preuve</th><th>Nom légal</th><th>Numéro</th><th>Adresse</th><th>État</th><th>Pourquoi</th><th>Source</th></tr></thead>
        <tbody>
          {candidats.map((c) => {
            const cle = `${c.schema_id}:${c.numero}`;
            return (
              <tr key={cle} className={choix === cle ? "choisi" : ""} onClick={() => setChoix(cle)}>
                <td><input type="radio" checked={choix === cle} onChange={() => setChoix(cle)} /></td>
                <td><span className={`niveau n${c.niveau}`}>{c.niveau}</span></td>
                <td>{c.nom_legal}</td>
                <td>{c.schema_id.toUpperCase()} {c.numero}</td>
                <td>{c.adresse}</td>
                <td>{c.actif === false ? "cessée" : c.actif ? "active" : "?"}</td>
                <td className="petit">{(c.raisons || []).join(" ; ")}</td>
                <td className="col-source" onClick={(e) => e.stopPropagation()}><Preuves preuves={c.preuves} /></td>
              </tr>
            );
          })}
          <tr className={choix === "aucun" ? "choisi" : ""} onClick={() => setChoix("aucun")}>
            <td><input type="radio" checked={choix === "aucun"} onChange={() => setChoix("aucun")} /></td>
            <td colSpan={7}>Aucune de ces entreprises (l'évaluation s'arrête ; vous pourrez corriger la demande)</td>
          </tr>
        </tbody>
      </table>
      <p className="petit">Niveaux : A = le site affiche le numéro officiel ; B = même nom légal et code postal ;
        C = lien fait par un annuaire ; D = seulement un nom proche.</p>
      <textarea placeholder="Commentaire (facultatif)" value={commentaire} onChange={(e) => setCommentaire(e.target.value)} />
      {erreur && <p className="erreur">{erreur}</p>}
      <button disabled={!choix} onClick={envoyer}>Continuer avec ce choix</button>
      <ListeSources sources={r0.sources} />
    </div>
  );
}

export function PauseExistence({ ev, onFait }) {
  const r1 = ev.resultats[1];
  const [commentaire, setCommentaire] = useState("");
  const [erreur, setErreur] = useState(null);
  async function envoyer(continuer) {
    try {
      await api.choix(ev.id, { type: "existence", continuer, commentaire: commentaire || null });
      onFait();
    } catch (e) { setErreur(e.message); }
  }
  return (
    <div className="pause">
      <h2>Pause · Étape 1 : procédure collective en cours</h2>
      <p><strong>{r1.statut} + À EXAMINER</strong> (règle {r1.regle}).</p>
      <Raisons r={r1} />
      {r1.alertes.map((a) => <p key={a.code}>{a.message} · Source : <Preuves preuves={a.preuves} /></p>)}
      <textarea placeholder="Commentaire (facultatif)" value={commentaire} onChange={(e) => setCommentaire(e.target.value)} />
      {erreur && <p className="erreur">{erreur}</p>}
      <div className="boutons">
        <button onClick={() => envoyer(true)}>Continuer l'évaluation</button>
        <button className="secondaire" onClick={() => envoyer(false)}>Arrêter ici</button>
      </div>
      <ListeSources sources={r1.sources} />
    </div>
  );
}

export function PauseSanctions({ ev, onFait }) {
  const r2 = ev.resultats[2];
  const corr = r2.details.correspondances || [];
  const [reponses, setReponses] = useState({});
  const [commentaire, setCommentaire] = useState("");
  const [erreur, setErreur] = useState(null);
  const complet = corr.every((c) => reponses[c.id]);

  async function envoyer() {
    try {
      await api.choix(ev.id, {
        type: "sanctions", commentaire: commentaire || null,
        reponses: corr.map((c) => ({ id: c.id, reponse: reponses[c.id] })),
      });
      onFait();
    } catch (e) { setErreur(e.message); }
  }

  return (
    <div className="pause">
      <h2>Pause · Étape 2 : est-ce la même personne ?</h2>
      <p>Un nom ressemble à une entrée de la liste consolidée UE des sanctions financières
        (liste du {r2.details.date_liste}). Comparez les deux colonnes.</p>
      {corr.map((c) => (
        <div key={c.id} className="correspondance">
          <table className="tableau cote">
            <thead><tr><th></th><th>Fournisseur ({c.type_nom})</th><th>Liste UE (entrée {c.entree_id})</th></tr></thead>
            <tbody>
              <tr><td>Nom</td><td>{c.nom_compare}</td><td>{c.nom_liste}</td></tr>
              <tr><td>Date de naissance</td><td>{c.naissance_fournisseur || "—"}</td><td>{(c.naissance_liste || []).join(", ") || "—"}</td></tr>
              <tr><td>Nationalité</td><td>{c.nationalite_fournisseur || "—"}</td><td>{(c.nationalite_liste || []).join(", ") || "—"}</td></tr>
              <tr><td>Alias</td><td>—</td><td className="petit">{(c.alias || []).slice(0, 8).join(" ; ")}</td></tr>
              <tr><td>Règlement</td><td>—</td><td>{c.reglement || "—"}</td></tr>
              <tr><td>Source</td><td>—</td><td><Preuves preuves={c.preuves} /></td></tr>
            </tbody>
          </table>
          <div className="boutons">
            {[["meme", "C'est la même personne"], ["pas_meme", "Ce n'est pas la même personne"], ["ne_sait_pas", "Je ne sais pas"]].map(([v, l]) => (
              <label key={v} className="radio">
                <input type="radio" name={c.id} checked={reponses[c.id] === v}
                  onChange={() => setReponses({ ...reponses, [c.id]: v })} /> {l}
              </label>
            ))}
          </div>
        </div>
      ))}
      <textarea placeholder="Commentaire (facultatif), ex. « né en 1985, la personne de la liste est née en 1962 »"
        value={commentaire} onChange={(e) => setCommentaire(e.target.value)} />
      {erreur && <p className="erreur">{erreur}</p>}
      <button disabled={!complet} onClick={envoyer}>Envoyer mes réponses</button>
      <p className="petit">« Même personne » arrête l'évaluation : c'est une interdiction légale (gel des avoirs), sans passage outre.</p>
    </div>
  );
}
