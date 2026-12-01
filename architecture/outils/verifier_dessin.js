// Vérification d'un dessin dans le lab (architecture/lab-architecture-supplier.html).
//
// Usage :
// 1. Servir le dossier architecture : python -m http.server 8765 --directory architecture
// 2. Ouvrir http://localhost:8765/lab-architecture-supplier.html
// 3. Coller ce fichier dans la console du navigateur, puis lancer :
//      await __chk('etape0_synthese.json', 1)
//    Le 2e argument est le numéro de la première flèche « nouvelle » : les traversées d'étiquettes
//    ne sont signalées que si la flèche ou l'étiquette a un numéro >= à ce nombre.
//
// Résultat :
//   ov = étiquettes qui se chevauchent ; lo = étiquette posée sur une brique ;
//   cr = flèche qui traverse une brique ; lx = flèche qui traverse une étiquette ;
//   ko = vérifications du lab en rouge.
// Avec 1, le dessin actuel donne 17 traversées « lx » anciennes (étapes 0 et 1), acceptées.
// Il a aussi 2 « ko » acceptés : CollecteCommune (le cache joue ce rôle) et « synthèse 1 sur 5 »
// (une seule flèche depuis resultats_etapes, pas d'étape 7).

window.__chk = async (file, from) => {
  const j = await fetch('/' + file + '?' + Date.now()).then(r => r.json());
  setState(validate(j)); render();
  const labs = [...document.querySelectorAll('svg text')]
    .filter(t => /^\d+\. /.test(t.textContent))
    .map(t => ({t: t.textContent, o: +t.textContent.split('.')[0], b: t.getBBox()}));
  const isNew = o => o >= from;
  const ov = [];
  for (let i = 0; i < labs.length; i++) for (let k = i + 1; k < labs.length; k++) {
    const a = labs[i].b, b = labs[k].b;
    if (a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height)
      ov.push(labs[i].t.slice(0, 30) + ' <> ' + labs[k].t.slice(0, 30));
  }
  const lo = [];
  for (const l of labs) for (const n of state.nodes) {
    if (n.type === 'zone') continue;
    const a = l.b;
    if (a.x < n.x + n.w && n.x < a.x + a.width && a.y < n.y + n.h && n.y < a.y + a.height)
      lo.push(l.t.slice(0, 30) + ' / ' + n.id);
  }
  const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  document.querySelector('svg').appendChild(p);
  const cr = [], lx = [];
  for (const e of state.edges) {
    p.setAttribute('d', edgeGeom(e).d);
    const L = p.getTotalLength();
    for (const n of state.nodes) {
      if (n.type === 'zone' || n.id === e.from || n.id === e.to) continue;
      for (let s = 0; s <= L; s += 4) {
        const q = p.getPointAtLength(s);
        if (q.x > n.x + 1 && q.x < n.x + n.w - 1 && q.y > n.y + 1 && q.y < n.y + n.h - 1) {
          cr.push(e.from + '->' + e.to + ' x ' + n.id); break;
        }
      }
    }
    for (const l of labs) {
      if (l.o === e.order) continue;
      if (!isNew(e.order) && !isNew(l.o)) continue;
      const b = l.b;
      for (let s = 0; s <= L; s += 3) {
        const q = p.getPointAtLength(s);
        if (q.x > b.x && q.x < b.x + b.width && q.y > b.y && q.y < b.y + b.height) {
          lx.push(e.from + '->' + e.to + ' traverse ' + l.t.replace(/^\d+\. /, '').slice(0, 25)); break;
        }
      }
    }
  }
  p.remove();
  return {n: state.nodes.length, e: state.edges.length, ov, lo, cr, lx,
          ko: runChecks().filter(c => !c.ok).map(c => c.titre)};
};
