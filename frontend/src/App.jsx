import { NavLink, Route, Routes } from "react-router-dom";
import NouvelleEvaluation from "./pages/NouvelleEvaluation.jsx";
import Historique from "./pages/Historique.jsx";
import Evaluation from "./pages/Evaluation.jsx";
import Contenu from "./pages/Contenu.jsx";
import Sources from "./pages/Sources.jsx";

export default function App() {
  return (
    <div className="page">
      <header className="entete">
        <strong>Évaluation de fournisseurs</strong>
        <nav>
          <NavLink to="/" end>Nouvelle évaluation</NavLink>
          <NavLink to="/historique">Historique</NavLink>
        </nav>
      </header>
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
  );
}
