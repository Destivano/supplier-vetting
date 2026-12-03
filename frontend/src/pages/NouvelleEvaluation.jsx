import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";
import EnTetePage from "../components/EnTetePage.jsx";

export const PAYS = [
  ["FR", "France"], ["PL", "Pologne"], ["FI", "Finlande"], ["DE", "Allemagne"],
  ["IT", "Italie"], ["ES", "Espagne"], ["BE", "Belgique"], ["NL", "Pays-Bas"],
  ["CH", "Suisse"], ["GB", "Royaume-Uni"], ["US", "États-Unis"], ["CN", "Chine"],
  ["TR", "Turquie"], ["inconnu", "Inconnu"],
];

// Formulaire de demande. Sert aussi à « Corriger la demande » (valeurs initiales + parent_id).
export function FormulaireDemande({ initiale = {}, parentId = null, libelle = "Lancer l'évaluation" }) {
  const navigate = useNavigate();
  const [demande, setDemande] = useState({
    nom: initiale.nom || "", pays: initiale.pays || "FR", site: initiale.site || "",
    produit: initiale.produit || "", montant: initiale.montant || "",
  });
  const [erreur, setErreur] = useState(null);
  const [envoi, setEnvoi] = useState(false);
  const champ = (k) => (e) => setDemande({ ...demande, [k]: e.target.value });

  async function envoyer(e) {
    e.preventDefault();
    setEnvoi(true);
    setErreur(null);
    try {
      const corps = {
        nom: demande.nom, pays: demande.pays, site: demande.site || null,
        produit: demande.produit || null,
        montant: demande.montant ? Number(String(demande.montant).replace(/\s/g, "")) : null,
        parent_id: parentId,
      };
      const { id } = await api.creer(corps);
      navigate(`/evaluations/${id}`);
    } catch (err) {
      setErreur(err.message);
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <form className="formulaire" onSubmit={envoyer}>
      <label>Nom du fournisseur *
        <input required value={demande.nom} onChange={champ("nom")} placeholder="ex. Etngroup" />
      </label>
      <label>Pays *
        <select value={demande.pays} onChange={champ("pays")}>
          {PAYS.map(([c, n]) => <option key={c} value={c}>{n}</option>)}
        </select>
      </label>
      <label>Site web (facultatif)
        <input value={demande.site} onChange={champ("site")} placeholder="ex. etngroup.fr" />
      </label>
      <label>Type de produit recherché (facultatif)
        <input value={demande.produit} onChange={champ("produit")} placeholder="ex. variateur de vitesse 15 kW" />
      </label>
      <label>Montant de la commande en € (facultatif)
        <input value={demande.montant} onChange={champ("montant")} placeholder="ex. 200000" inputMode="numeric" />
      </label>
      {erreur && <p className="erreur">{erreur}</p>}
      <button type="submit" disabled={envoi}>{envoi ? "Envoi…" : libelle}</button>
    </form>
  );
}

export default function NouvelleEvaluation() {
  return (
    <section>
      <EnTetePage fil={[["Achats"], ["Fournisseurs"]]} section="Nouvelle évaluation" titre="Évaluer un fournisseur">
        <p className="chapeau">
          Le nom et le pays suffisent. L'outil cherche l'entreprise dans les registres publics et sur
          le web, puis propose un projet de décision expliqué. Vous décidez.
        </p>
      </EnTetePage>
      <div className="conteneur contenu">
        <FormulaireDemande />
      </div>
    </section>
  );
}
