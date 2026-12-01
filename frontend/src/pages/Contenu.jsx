import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api.js";
import { dateFr } from "../components/Resultat.jsx";

// Contenu enregistré d'une source (table sources_cache) : la preuve telle qu'elle a été lue.
export default function Contenu() {
  const { id } = useParams();
  const [s, setS] = useState(null);
  const [erreur, setErreur] = useState(null);
  const [brut, setBrut] = useState(false);
  useEffect(() => { api.source(id).then(setS).catch((e) => setErreur(e.message)); }, [id]);
  if (erreur) return <p className="erreur">{erreur}</p>;
  if (!s) return <p>Chargement…</p>;
  const texte = !brut && s.texte_nettoye ? s.texte_nettoye : s.contenu;
  return (
    <section>
      <h1>Contenu enregistré n° {s.id}</h1>
      <p>Source : <strong>{s.source}</strong> · <a href={s.url} target="_blank" rel="noreferrer">{s.url}</a></p>
      <p className="petit">Récupéré le {dateFr(s.recupere_le)} · HTTP {s.statut_http} · empreinte {s.hash.slice(0, 16)}…</p>
      {s.texte_nettoye && (
        <button className="secondaire" onClick={() => setBrut(!brut)}>
          {brut ? "Voir le texte nettoyé" : "Voir le contenu brut"}
        </button>
      )}
      <pre className="brut">{texte}</pre>
      {s.tronque && <p className="petit">(contenu tronqué à l'affichage)</p>}
    </section>
  );
}
