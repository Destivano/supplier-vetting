import { Link, NavLink, Route, Routes } from "react-router-dom";
import NouvelleEvaluation from "./pages/NouvelleEvaluation.jsx";
import Historique from "./pages/Historique.jsx";
import Evaluation from "./pages/Evaluation.jsx";
import Contenu from "./pages/Contenu.jsx";
import Sources from "./pages/Sources.jsx";

export default function App() {
  return (
    <>
      <header className="entete">
        <div className="conteneur entete-interieur">
          <Link to="/" className="marque">Évaluation fournisseurs</Link>
          <nav>
            <NavLink to="/" end>Nouvelle évaluation</NavLink>
            <NavLink to="/historique">Historique</NavLink>
          </nav>
        </div>
      </header>
      <main className="principal">
        <Routes>
          <Route path="/" element={<NouvelleEvaluation />} />
          <Route path="/historique" element={<Historique />} />
          <Route path="/evaluations/:id" element={<Evaluation />} />
          <Route path="/contenu/:id" element={<Contenu />} />
          <Route path="/evaluations/:id/sources" element={<Sources />} />
        </Routes>
      </main>
      <footer className="pied">
        <div className="conteneur pied-interieur">
          <span>Évaluation de fournisseurs industriels</span>
          <span>Données publiques, recherche web et LLM. Les statuts viennent de règles ; l'acheteur décide.</span>
        </div>
      </footer>
    </>
  );
}
