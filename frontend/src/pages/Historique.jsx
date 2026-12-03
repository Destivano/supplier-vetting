import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { libelleEtat } from "../components/Frise.jsx";
import EnTetePage from "../components/EnTetePage.jsx";

// Historique : liste des évaluations (nom, date, projet, décision). Les évaluations reliées par
// « Corriger la demande » sont montrées ensemble.
export default function Historique() {
  const [liste, setListe] = useState([]);
  const [nom, setNom] = useState("");

  useEffect(() => {
    const t = setTimeout(() => api.lister(nom).then(setListe).catch(() => setListe([])), 250);
    return () => clearTimeout(t);
  }, [nom]);

  // Regroupe chaque chaîne de corrections sous sa première évaluation.
  const parId = Object.fromEntries(liste.map((e) => [e.id, e]));
  const racine = (e) => { let x = e; while (x.parent_id && parId[x.parent_id]) x = parId[x.parent_id]; return x.id; };
  const groupes = {};
  for (const e of liste) (groupes[racine(e)] = groupes[racine(e)] || []).push(e);
  const ordre = Object.keys(groupes).sort((a, b) => Math.max(...groupes[b].map((e) => e.id)) - Math.max(...groupes[a].map((e) => e.id)));

  return (
    <section>
      <EnTetePage fil={[["Achats"], ["Fournisseurs"]]} section="Historique" titre="Historique des évaluations">
        <p className="chapeau">Toutes les évaluations. Une demande corrigée apparaît sous l'évaluation qu'elle corrige.</p>
      </EnTetePage>
      <div className="conteneur contenu">
      <input className="filtre" placeholder="Filtrer par nom" value={nom} onChange={(e) => setNom(e.target.value)} />
      <table className="tableau">
        <thead><tr><th>N°</th><th>Fournisseur</th><th>Pays</th><th>Date</th><th>État</th><th>Projet</th><th>Décision</th></tr></thead>
        <tbody>
          {ordre.flatMap((g) => groupes[g].sort((a, b) => a.id - b.id).map((e, i) => (
            <tr key={e.id} className={i > 0 ? "reliee" : ""}>
              <td><Link to={`/evaluations/${e.id}`}>{e.id}</Link></td>
              <td>{i > 0 && "↳ "}{e.demande.nom}{e.parent_id && <span className="petit"> (corrige n° {e.parent_id})</span>}</td>
              <td>{e.demande.pays}</td>
              <td>{new Date(e.cree_le).toLocaleString("fr-FR")}</td>
              <td>{libelleEtat(e.etat)}</td>
              <td>{e.projet || "—"}</td>
              <td>{e.decision ? `${e.decision.decision}${e.decision.decision_modifiee ? " → " + e.decision.decision_modifiee : ""}${e.decision.condition ? " (" + e.decision.condition + ")" : ""}` : "—"}</td>
            </tr>
          )))}
        </tbody>
      </table>
      </div>
    </section>
  );
}
