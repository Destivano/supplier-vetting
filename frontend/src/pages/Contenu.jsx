import { useEffect, useRef, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { dateFr } from "../components/Resultat.jsx";
import EnTetePage from "../components/EnTetePage.jsx";

// Écran « Copie enregistrée » : la source telle que l'outil l'a lue (table sources_cache), et la
// partie qui prouve la ligne (phrase citée ou champ JSON) surlignée. Le contenu est toujours affiché
// comme du texte (jamais le HTML d'origine injecté dans la page).
export default function Contenu() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const citation = params.get("citation");
  const champ = params.get("champ");
  const [s, setS] = useState(null);
  const [erreur, setErreur] = useState(null);
  const [brut, setBrut] = useState(false);
  const marque = useRef(null);

  useEffect(() => {
    api.source(id, { citation, champ }).then(setS).catch((e) => setErreur(e.message));
  }, [id, citation, champ]);
  useEffect(() => {
    if (marque.current) marque.current.scrollIntoView({ block: "center" });
  }, [s, brut]);

  if (erreur) return <p className="conteneur contenu erreur">{erreur}</p>;
  if (!s) return <p className="conteneur contenu">Chargement…</p>;
  const a = s.affichage || {};
  const surligne = !brut && a.surlignage;
  return (
    <section>
      <EnTetePage fil={[["Sources"]]} section={`Copie n° ${s.id}`} titre="Copie enregistrée">
        <p className="chapeau">Récupérée le {dateFr(s.recupere_le)} · source : {s.source} · HTTP {s.statut_http}</p>
      </EnTetePage>
      <div className="conteneur contenu">
      <p className="petit">Adresse d'origine : <a href={s.url} target="_blank" rel="noreferrer">{s.url}</a></p>
      <p className="petit">Cette copie montre ce que l'outil a vu, et quand. La page en ligne a pu changer depuis.</p>
      {(citation || champ) && (
        a.trouve
          ? <p className="trouve">Partie surlignée : {champ && <>champ <code>{champ}</code></>}
              {champ && citation && " · "}{citation && <>« {citation} »</>}</p>
          : <p className="erreur">Passage non retrouvé dans cette copie{citation && <> : « {citation} »</>}.</p>
      )}
      <div className="boutons">
        <button className="secondaire" onClick={() => setBrut(!brut)}>
          {brut ? "Revenir à la partie surlignée" : "Voir le contenu brut complet"}
        </button>
      </div>
      {!brut && a.titre && <p className="petit">{a.titre}</p>}
      {brut ? (
        <pre className="brut">{s.contenu}</pre>
      ) : surligne ? (
        <pre className="brut">
          {a.texte.slice(0, a.surlignage[0])}
          <mark ref={marque}>{a.texte.slice(a.surlignage[0], a.surlignage[1])}</mark>
          {a.texte.slice(a.surlignage[1])}
        </pre>
      ) : (
        <pre className="brut">{a.texte || s.texte_nettoye || s.contenu}</pre>
      )}
      {((brut && s.tronque) || (!brut && a.tronque)) && <p className="petit">(contenu raccourci à l'affichage)</p>}
      </div>
    </section>
  );
}
