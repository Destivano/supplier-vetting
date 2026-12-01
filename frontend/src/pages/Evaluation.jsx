import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import Frise, { libelleEtat } from "../components/Frise.jsx";
import { PauseExistence, PauseIdentification, PauseSanctions } from "../components/Pauses.jsx";
import { Bandeau, CarteEtape, Decision, Mesures } from "../components/Synthese.jsx";
import Correction from "../components/Correction.jsx";

export default function Evaluation() {
  const { id } = useParams();
  const [ev, setEv] = useState(null);
  const [erreur, setErreur] = useState(null);

  const charger = useCallback(() => api.lire(id).then(setEv).catch((e) => setErreur(e.message)), [id]);

  useEffect(() => {
    setEv(null);
    charger();
    const t = setInterval(charger, 2000); // suivi : interrogation toutes les 2 secondes
    return () => clearInterval(t);
  }, [charger]);

  if (erreur && !ev) return <p className="erreur">{erreur}</p>;
  if (!ev) return <p>Chargement…</p>;
  const d = ev.demande;
  const res = ev.resultats;
  const liees = ev.evaluations_reliees || {};
  return (
    <section>
      <h1>{d.nom} <small>({d.pays}{d.site ? ` · ${d.site}` : ""}{d.produit ? ` · produit : ${d.produit}` : ""}
        {d.montant ? ` · montant : ${Number(d.montant).toLocaleString("fr-FR")} €` : ""})</small></h1>
      <p className="petit">Évaluation n° {ev.id} · créée le {new Date(ev.cree_le).toLocaleString("fr-FR")} ·
        état : <strong>{libelleEtat(ev.etat)}</strong>
        {liees.parent && <> · corrige l'évaluation <Link to={`/evaluations/${liees.parent}`}>n° {liees.parent}</Link></>}
        {liees.enfants && liees.enfants.length > 0 && <> · corrigée par {liees.enfants.map((e) => <Link key={e} to={`/evaluations/${e}`}> n° {e}</Link>)}</>}
      </p>
      <Frise ev={ev} />
      {ev.etat === "erreur" && <p className="erreur">Erreur : {ev.erreur}</p>}
      {ev.etat === "pause_identification" && <PauseIdentification ev={ev} onFait={charger} />}
      {ev.etat === "pause_existence" && <PauseExistence ev={ev} onFait={charger} />}
      {ev.etat === "pause_sanctions" && <PauseSanctions ev={ev} onFait={charger} />}

      <Bandeau ev={ev} />
      <Mesures ev={ev} />

      {[0, 1, 2].filter((n) => res[n]).map((n) => <CarteEtape key={n} ev={ev} r={res[n]} onFait={charger} />)}
      <div className="grille">
        {[3, 4, 5, 6].filter((n) => res[n]).map((n) => <CarteEtape key={n} ev={ev} r={res[n]} onFait={charger} />)}
      </div>

      {ev.projet && ev.synthese && ev.synthese.manques.length > 0 && (
        <div className="carte">
          <h3>Ce qui manque (INFORMATION INSUFFISANTE)</h3>
          <ul>{ev.synthese.manques.map((m, i) => <li key={i}>{m}</li>)}</ul>
          <p className="petit">« Rien trouvé » veut dire « rien trouvé dans les sources consultées », jamais « rien n'existe ».</p>
        </div>
      )}

      <Decision ev={ev} onFait={charger} />
      {(ev.projet || ev.etat.startsWith("pause")) && <Correction ev={ev} />}
    </section>
  );
}
