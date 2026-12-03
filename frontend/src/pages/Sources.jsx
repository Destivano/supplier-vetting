import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import { NOMS_ETAPES } from "../components/Frise.jsx";
import { Preuves, dateFr } from "../components/Resultat.jsx";
import EnTetePage from "../components/EnTetePage.jsx";

// Écran « Sources » : toutes les sources de l'évaluation, avec URL, date, citations exactes.
export default function Sources() {
  const { id } = useParams();
  const [d, setD] = useState(null);
  useEffect(() => { api.sources(id).then(setD); }, [id]);
  if (!d) return <p className="conteneur contenu">Chargement…</p>;
  return (
    <section>
      <EnTetePage fil={[["Historique", "/historique"], [`Évaluation n° ${id}`, `/evaluations/${id}`]]} section="Sources"
        titre="Sources consultées">
        <p className="chapeau">Chaque source, sa date de récupération et les citations exactes lues par l'outil.</p>
      </EnTetePage>
      <div className="conteneur contenu">
      <p><Link to={`/evaluations/${id}`}>← Retour à l'évaluation</Link></p>
      {Object.entries(NOMS_ETAPES).map(([n, nom]) => {
        const sources = d.sources.filter((s) => String(s.etape) === n);
        const faits = d.faits.filter((f) => String(f.etape) === n);
        if (!sources.length && !faits.length) return null;
        return (
          <div className="carte" key={n}>
            <h3>Étape {n} · {nom}</h3>
            {faits.length > 0 && (
              <>
                <h4>Faits extraits et vérifiés (citation exacte)</h4>
                <table className="tableau">
                  <thead><tr><th>Champ</th><th>Valeur</th><th>Citation</th><th>Source</th></tr></thead>
                  <tbody>
                    {faits.map((f, i) => (
                      <tr key={i}>
                        <td>{f.champ}</td><td>{f.valeur}</td><td><em>« {f.passage || f.citation} »</em></td>
                        <td className="petit">{f.url}<br />
                          {dateFr(f.recupere_le)} · modèle {f.modele} · prompt {f.version_prompt}
                          <Preuves preuves={f.preuve ? [f.preuve] : []} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
            <h4>Sources consultées</h4>
            <table className="tableau">
              <thead><tr><th>Source</th><th>URL</th><th>Récupérée le</th><th>Contenu</th></tr></thead>
              <tbody>
                {sources.map((s, i) => (
                  <tr key={i} className={s.erreur ? "en-panne" : ""}>
                    <td>{s.nom}</td>
                    <td className="petit">{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{s.url}</a> : "—"}</td>
                    <td>{s.erreur ? `indisponible (${s.erreur})` : dateFr(s.recupere_le)}{s.perimee && " (ancienne réponse)"}</td>
                    <td>{s.source_cache_id ? <Link to={`/contenu/${s.source_cache_id}`}>voir</Link> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
      </div>
    </section>
  );
}
