// Petit client pour l'API FastAPI (servie sous /api).
const BASE = "/api";

async function appel(methode, chemin, corps) {
  const rep = await fetch(BASE + chemin, {
    method: methode,
    headers: corps ? { "Content-Type": "application/json" } : undefined,
    body: corps ? JSON.stringify(corps) : undefined,
  });
  const texte = await rep.text();
  const donnees = texte ? JSON.parse(texte) : null;
  if (!rep.ok) {
    const detail = donnees && donnees.detail;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail || rep.statusText));
  }
  return donnees;
}

export const api = {
  creer: (demande) => appel("POST", "/evaluations", demande),
  lister: (nom) => appel("GET", "/evaluations" + (nom ? `?nom=${encodeURIComponent(nom)}` : "")),
  lire: (id) => appel("GET", `/evaluations/${id}`),
  sources: (id) => appel("GET", `/evaluations/${id}/sources`),
  source: (id, surlignage = {}) => {
    const q = new URLSearchParams();
    if (surlignage.citation) q.set("citation", surlignage.citation);
    if (surlignage.champ) q.set("champ", surlignage.champ);
    const suite = q.toString();
    return appel("GET", `/sources/${id}` + (suite ? `?${suite}` : ""));
  },
  choix: (id, corps) => appel("POST", `/evaluations/${id}/choix`, corps),
  examen: (id, corps) => appel("POST", `/evaluations/${id}/examen`, corps),
  decision: (id, corps) => appel("POST", `/evaluations/${id}/decision`, corps),
  suggestion: (id) => appel("POST", `/evaluations/${id}/suggestion`),
};
