import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api.js";

export default function Evaluation() {
  const { id } = useParams();
  const [ev, setEv] = useState(null);

  useEffect(() => {
    let actif = true;
    const charger = () => api.lire(id).then((d) => actif && setEv(d)).catch(() => {});
    charger();
    const t = setInterval(charger, 2000);
    return () => { actif = false; clearInterval(t); };
  }, [id]);

  if (!ev) return <p>Chargement…</p>;
  return (
    <section>
      <h1>{ev.demande.nom} <small>({ev.demande.pays})</small></h1>
      <p>État : <strong>{ev.etat}</strong></p>
      <pre className="brut">{JSON.stringify(ev, null, 2)}</pre>
    </section>
  );
}
