import { useState } from "react";
import { api } from "../api.js";
import { FormulaireDemande } from "../pages/NouvelleEvaluation.jsx";

// « Corriger la demande » : une nouvelle évaluation, reliée à l'ancienne (parent_id), refait toutes
// les étapes. L'assistant IA peut proposer une demande corrigée (jamais un statut).
export default function Correction({ ev }) {
  const [ouvert, setOuvert] = useState(false);
  const [initiale, setInitiale] = useState(ev.demande);
  const [cle, setCle] = useState(0);
  const [proposition, setProposition] = useState(null);
  const [attente, setAttente] = useState(false);

  async function proposer() {
    setAttente(true);
    setProposition(null);
    try {
      const p = await api.suggestion(ev.id);
      setProposition(p);
      if (p.demande) {
        setInitiale({ ...ev.demande, ...p.demande });
        setCle((k) => k + 1);
        setOuvert(true);
      }
    } catch (e) {
      setProposition({ erreur: e.message });
    } finally {
      setAttente(false);
    }
  }

  return (
    <div className="carte">
      <h3>Préciser ou corriger la demande</h3>
      <p className="petit">Une nouvelle évaluation est créée, reliée à celle-ci ; toutes les étapes sont refaites.</p>
      <div className="boutons">
        <button className="secondaire" onClick={() => setOuvert(!ouvert)}>Corriger la demande</button>
        <button className="secondaire" disabled={attente} onClick={proposer}>
          {attente ? "L'assistant cherche…" : "Proposer une correction (assistant IA)"}
        </button>
      </div>
      {proposition && (
        <div className="proposition">
          {proposition.erreur && <p className="erreur">{proposition.erreur}</p>}
          {proposition.message && <p>{proposition.message}</p>}
          {proposition.demande && (
            <p>Proposition : <strong>{proposition.demande.nom}</strong>
              {proposition.demande.pays && <> · {proposition.demande.pays}</>}
              {proposition.demande.site && <> · {proposition.demande.site}</>}
              <br /><span className="petit">Source : <a href={proposition.source_url} target="_blank" rel="noreferrer">{proposition.source_url}</a>
                {" "}— « {proposition.citation} » (citation vérifiée mot pour mot)</span></p>
          )}
          {proposition.resume && (
            <div className="raisonnement">
              <p><strong>Raisonnement de l'assistant</strong> <span className="petit">(explication, non vérifiée)</span><br />{proposition.resume}</p>
              {proposition.reflexion && (
                <details>
                  <summary className="petit">Voir la réflexion complète</summary>
                  <p className="petit reflexion">{proposition.reflexion}</p>
                </details>
              )}
            </div>
          )}
          <p className="petit">La proposition ne valide rien : vous la lancez vous-même, et toutes les étapes sont refaites.</p>
        </div>
      )}
      {ouvert && <FormulaireDemande key={cle} initiale={initiale} parentId={ev.id} libelle="Relancer avec cette demande" />}
    </div>
  );
}
