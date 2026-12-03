import { Link } from "react-router-dom";

// En-tête d'une page : sous-barre blanche (fil d'Ariane + titre de section), puis bandeau foncé
// pleine largeur avec le titre de la page.
export default function EnTetePage({ fil = [], section, titre, children }) {
  return (
    <>
      <div className="sous-barre">
        <div className="conteneur">
          <div className="fil">
            {fil.map(([libelle, lien], i) => (
              <span key={i}>/ {lien ? <Link to={lien}>{libelle}</Link> : libelle} </span>
            ))}
          </div>
          <div className="section-titre">{section}</div>
        </div>
      </div>
      <div className="bandeau-page">
        <div className="conteneur">
          <h1>{titre}</h1>
          {children}
        </div>
      </div>
    </>
  );
}
