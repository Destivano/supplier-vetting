import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api.js";
import Frise, { libelleEtat } from "../components/Frise.jsx";
import { PauseExistence, PauseIdentification, PauseSanctions } from "../components/Pauses.jsx";
import { ListeFaits, ListeSources, Raisons, Statut, TitreEtape } from "../components/Resultat.jsx";

export default function Evaluation() {
  const { id } = useParams();
  const [ev, setEv] = useState(null);
  const [erreur, setErreur] = useState(null);

  const charger = useCallback(() => api.lire(id).then(setEv).catch((e) => setErreur(e.message)), [id]);

  useEffect(() => {
    charger();
    const t = setInterval(charger, 2000);
    return () => clearInterval(t);
  }, [charger]);

  if (erreur && !ev) return <p className="erreur">{erreur}</p>;
  if (!ev) return <p>Chargement…</p>;
  const d = ev.demande;
  return (
    <section>
      <h1>{d.nom} <small>({d.pays}{d.site ? ` · ${d.site}` : ""})</small></h1>
      <p className="petit">Évaluation n° {ev.id} · créée le {new Date(ev.cree_le).toLocaleString("fr-FR")} ·
        état : <strong>{libelleEtat(ev.etat)}</strong></p>
      <Frise ev={ev} />
      {ev.etat === "erreur" && <p className="erreur">Erreur : {ev.erreur}</p>}
      {ev.etat === "pause_identification" && <PauseIdentification ev={ev} onFait={charger} />}
      {ev.etat === "pause_existence" && <PauseExistence ev={ev} onFait={charger} />}
      {ev.etat === "pause_sanctions" && <PauseSanctions ev={ev} onFait={charger} />}
      {Object.values(ev.resultats).map((r) => (
        <div key={r.etape} className="carte">
          <TitreEtape n={r.etape} />
          <p><Statut statut={r.statut} alertes={r.alertes} /> <span className="petit">règle {r.regle}</span></p>
          <Raisons r={r} />
          <ListeFaits faits={r.faits} />
          <ListeSources sources={r.sources} />
        </div>
      ))}
    </section>
  );
}
