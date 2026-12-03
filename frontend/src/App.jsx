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
        <div className="entete-interieur">
          <Link to="/" className="marque">
            <span className="marque-pastille" aria-hidden="true">ÉF</span>
            <span>Évaluation de fournisseurs</span>
          </Link>
          <nav>
            <NavLink to="/" end>Nouvelle évaluation</NavLink>
            <NavLink to="/historique">Historique</NavLink>
          </nav>
          <Link to="/" className="bouton-entete">Évaluer un fournisseur</Link>
        </div>
      </header>
      <div className="page">
        <main>
          <Routes>
            <Route path="/" element={<NouvelleEvaluation />} />
            <Route path="/historique" element={<Historique />} />
            <Route path="/evaluations/:id" element={<Evaluation />} />
            <Route path="/contenu/:id" element={<Contenu />} />
            <Route path="/evaluations/:id/sources" element={<Sources />} />
          </Routes>
        </main>
      </div>
      <footer className="pied">
        <div className="pied-interieur">
          <span>Évaluation de fournisseurs industriels · données publiques, recherche web et LLM</span>
          <span>L'IA extrait, la règle décide. Vous décidez.</span>
        </div>
      </footer>
    </>
  );
}
