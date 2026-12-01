import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";

export default function Historique() {
  const [liste, setListe] = useState([]);
  const [nom, setNom] = useState("");

  useEffect(() => {
    const t = setTimeout(() => api.lister(nom).then(setListe).catch(() => setListe([])), 250);
    return () => clearTimeout(t);
  }, [nom]);

  return (
    <section>
      <h1>Historique</h1>
      <input className="filtre" placeholder="Filtrer par nom" value={nom} onChange={(e) => setNom(e.target.value)} />
      <table className="tableau">
        <thead><tr><th>#</th><th>Fournisseur</th><th>Pays</th><th>Date</th><th>État</th></tr></thead>
        <tbody>
          {liste.map((e) => (
            <tr key={e.id}>
              <td><Link to={`/evaluations/${e.id}`}>{e.id}</Link></td>
              <td>{e.demande.nom}</td>
              <td>{e.demande.pays}</td>
              <td>{new Date(e.cree_le).toLocaleString("fr-FR")}</td>
              <td>{e.etat}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
