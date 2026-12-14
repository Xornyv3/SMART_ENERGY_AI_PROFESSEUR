import {ArrowRight} from 'lucide-react';
import type {Page} from './types';
import './home.css';

const steps = [
  {title: 'Importer les relevés du bâtiment', text: 'Le fichier CSV contient les dates et l’énergie consommée pour chaque heure. Vous pouvez choisir vos mesures, un jeu UCI réel ou une simulation.'},
  {title: 'Tester les prévisions sur le passé', text: 'Le modèle est ajusté sur une première partie de l’historique. Ses estimations sont ensuite comparées aux relevés suivants.'},
  {title: 'Prévoir après la dernière mesure', text: 'Sélectionnez une durée disponible à partir de l’historique. Le graphique sépare les mesures du test des estimations futures.'},
  {title: 'Comparer les journées', text: 'Les journées complètes sont regroupées à partir de leurs 24 valeurs horaires. Le nuage de points et le dendrogramme montrent les rapprochements.'},
];

export default function Home({go}: {go: (page: Page) => void}) {
  return <main className="landing fade">
    <section className="home-intro"><div className="home-intro-copy">
      <p className="home-section-label">Smart Energy AI</p><h1>Prévoir la consommation à partir de vos relevés</h1>
      <div className="project-credit"><div><strong>Projet réalisé par les étudiants de 2-GEIN — ENSAM Rabat</strong><p>Sous l’encadrement de Pr. Dafrallah</p><span>Alalgui Abdoullah · Bel Arbi Zakariae · Kabli Souhail</span></div></div>
      <p className="home-lead">Les relevés horaires permettent de suivre la consommation, vérifier une prévision sur les données passées et comparer les profils des journées.</p>
      <div className="home-actions"><button className="btn primary" onClick={() => go('analyser')}>Importer un fichier <ArrowRight size={18}/></button><a className="home-link" href="#parcours">Voir les étapes du projet</a></div>
      <p className="home-format">Mesures horaires. Énergie exprimée en Wh par heure.</p>
    </div><div className="home-intro-aside"><img className="home-intro-logo" src="/assets/smart-energy-mark.svg" alt="Logo Smart Energy AI"/><p className="home-section-label">De la mesure au résultat</p><p>Comparer les relevés, calculer les erreurs du test et estimer les périodes suivantes.</p><span>Une analyse est lancée pour chaque fichier.</span></div></section>
    <section className="home-context"><div className="home-context-image"><img src="/assets/energy-context.png" alt="Illustration d’un compteur électrique" loading="lazy"/><span>Illustration d’un compteur électrique</span></div><div className="home-context-copy"><h2>Pourquoi analyser l’historique ?</h2><p>Plusieurs jours de relevés montrent les heures actives, les consommations récurrentes et les écarts inhabituels.</p><p>La prévision reste une estimation. Un démarrage de machine, un changement d’utilisation ou une panne peut produire un écart.</p><button className="home-link" onClick={() => go('analyser')}>Commencer avec un exemple <ArrowRight size={16}/></button></div></section>
    <section className="home-analysis" id="parcours" aria-labelledby="steps-title"><div className="home-analysis-heading"><h2 id="steps-title">Les étapes du projet</h2><p>Le même parcours s’applique à chaque bâtiment et à chaque période importée.</p></div><ol className="project-steps">{steps.map((step, i) => <li key={step.title}><span className="project-step-number">{i+1}</span><div><h3>{step.title}</h3><p>{step.text}</p></div></li>)}</ol></section>
    <section className="home-start"><div><h2>Choisir un historique</h2><p>Les exemples couvrent différentes durées. Les simulations sont séparées du jeu UCI réel.</p></div><button className="btn primary" onClick={() => go('analyser')}>Ouvrir l’import <ArrowRight size={17}/></button></section>
  </main>;
}
