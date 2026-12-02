import { Statut } from "./Resultat.jsx";

// Frise de suivi : une ligne par étape, de 0 à 6 (en attente, en cours…, en pause, non lancée,
// ou le statut final). Une étape en cours a un reflet animé ; le texte dit toujours l'état.
export const NOMS_ETAPES = {
  0: "Identité", 1: "Existence légale", 2: "Sanctions", 3: "Signaux de fraude",
  4: "Type et produits", 5: "Solidité", 6: "Événements négatifs",
};

const LIBELLES_ETAT = {
  creee: "créée", identification: "identification", pause_identification: "en pause (identité)",
  existence: "existence légale", pause_existence: "en pause (existence)", sanctions: "sanctions",
  pause_sanctions: "en pause (sanctions)", etapes_paralleles: "étapes 3 à 6 en cours",
  synthese: "synthèse", en_attente_decision: "en attente de votre décision", decidee: "décidée",
  erreur: "erreur",
};

export function libelleEtat(etat) {
  return LIBELLES_ETAT[etat] || etat;
}

export default function Frise({ ev }) {
  const prog = ev.progression || {};
  const arret = ev.arret;
  return (
    <ol className="frise">
      {Object.entries(NOMS_ETAPES).map(([n, nom]) => {
        let etat = prog[n] || "en attente";
        if (arret && !prog[n]) etat = "non lancée";
        const r = ev.resultats && ev.resultats[n];
        return (
          <li key={n} className={`case ${etat.replace(" ", "-")}`}>
            <span className="num">{n}</span>
            <span className="nom">{nom}</span>
            <span className="etat">
              {r && etat === "finie" ? <Statut statut={r.statut} alertes={r.alertes} />
                : etat === "en cours" ? "en cours…" : etat}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
