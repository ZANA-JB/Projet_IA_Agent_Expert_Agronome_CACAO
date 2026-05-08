import { Link } from 'react-router-dom';

const Home = () => {
  return (
    <>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=DM+Serif+Display:ital@0;1&family=DM+Sans:wght@300;400;500;600&display=swap');

        .sac-root {
          font-family: 'DM Sans', sans-serif;
          background: linear-gradient(135deg, #1C3A2F, #25603F);
          min-height: 100vh;
          width: 100%;
          color: #F0EDE6;
        }

        /* ── HERO ── */
        .hero {
          position: relative;
          overflow: hidden;
          background: #1C3A2F;
          padding: 96px 24px 80px;
          text-align: center;
        }
        .hero::before {
          content: '';
          position: absolute;
          inset: 0;
          background:
            radial-gradient(ellipse 60% 50% at 20% 80%, rgba(94,184,130,0.18) 0%, transparent 70%),
            radial-gradient(ellipse 50% 60% at 80% 20%, rgba(212,167,60,0.14) 0%, transparent 70%);
          pointer-events: none;
        }
        .hero-eyebrow {
          display: inline-block;
          font-family: 'DM Sans', sans-serif;
          font-size: 11px;
          font-weight: 600;
          letter-spacing: 0.18em;
          text-transform: uppercase;
          color: #7DD5A0;
          border: 1px solid rgba(125,213,160,0.35);
          border-radius: 100px;
          padding: 6px 16px;
          margin-bottom: 28px;
        }
        .hero-title {
          font-family: 'DM Serif Display', serif;
          font-size: clamp(2.6rem, 6vw, 4.4rem);
          font-weight: 400;
          color: #F0EDE6;
          line-height: 1.13;
          margin: 0 auto 20px;
          max-width: 780px;
        }
        .hero-title em {
          font-style: italic;
          color: #D4A73C;
        }
        .hero-desc {
          font-size: clamp(1rem, 2vw, 1.15rem);
          color: rgba(240,237,230,0.72);
          max-width: 560px;
          margin: 0 auto 48px;
          line-height: 1.7;
          font-weight: 300;
        }
        .hero-cta {
          display: flex;
          gap: 16px;
          justify-content: center;
          flex-wrap: wrap;
        }
        .btn-primary {
          display: inline-flex;
          align-items: center;
          gap: 8px;
          padding: 14px 32px;
          background: #D4A73C;
          color: #1C3A2F;
          border-radius: 8px;
          font-weight: 600;
          font-size: 0.95rem;
          text-decoration: none;
          transition: background 0.2s, transform 0.15s;
          border: none;
          cursor: pointer;
        }
        .btn-primary:hover { background: #C49830; transform: translateY(-2px); }

        .btn-secondary {
          display: inline-flex;
          align-items: center;
          gap: 8px;
          padding: 14px 32px;
          background: transparent;
          color: #F0EDE6;
          border-radius: 8px;
          font-weight: 500;
          font-size: 0.95rem;
          text-decoration: none;
          border: 1px solid rgba(240,237,230,0.35);
          transition: border-color 0.2s, background 0.2s, transform 0.15s;
          cursor: pointer;
        }
        .btn-secondary:hover {
          border-color: rgba(240,237,230,0.7);
          background: rgba(240,237,230,0.07);
          transform: translateY(-2px);
        }

        /* ── SERVEUR STRIP ── */
        .server-strip {
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 12px;
          padding: 14px 24px;
          background: #EDEAE3;
          border-bottom: 1px solid #DDD9D0;
          flex-wrap: wrap;
        }
        .server-label {
          font-size: 0.78rem;
          font-weight: 600;
          letter-spacing: 0.1em;
          text-transform: uppercase;
          color: #6B6560;
        }
        .badge-online {
          display: flex; align-items: center; gap: 6px;
          padding: 4px 12px;
          background: #D6F0E2;
          color: #1A6640;
          border-radius: 100px;
          font-size: 0.8rem;
          font-weight: 600;
        }
        .badge-offline {
          display: flex; align-items: center; gap: 6px;
          padding: 4px 12px;
          background: #FDE8E8;
          color: #9B1C1C;
          border-radius: 100px;
          font-size: 0.8rem;
          font-weight: 600;
        }
        .dot {
          width: 7px; height: 7px;
          border-radius: 50%;
          animation: pulse 2s infinite;
        }
        .dot-green { background: #1A6640; }
        .dot-red   { background: #9B1C1C; animation: none; }
        @keyframes pulse {
          0%, 100% { opacity: 1; } 50% { opacity: 0.35; }
        }

        /* ── MAIN CONTENT ── */
        .page-body {
          max-width: 1100px;
          margin: 0 auto;
          padding: 72px 24px 96px;
        }

        /* ── FEATURES ── */
        .section-label {
          font-size: 11px;
          font-weight: 600;
          letter-spacing: 0.18em;
          text-transform: uppercase;
          color: #5E9E76;
          margin-bottom: 12px;
        }
        .section-title {
          font-family: 'DM Serif Display', serif;
          font-size: clamp(1.7rem, 3.5vw, 2.4rem);
          color: #1C3A2F;
          margin-bottom: 48px;
          font-weight: 400;
        }
        .features-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
          gap: 24px;
          margin-bottom: 80px;
        }
        .feature-card {
          background: #fff;
          border: 1px solid #E4E0D8;
          border-radius: 16px;
          padding: 32px 28px;
          transition: box-shadow 0.2s, transform 0.2s;
          position: relative;
          overflow: hidden;
        }
        .feature-card::after {
          content: '';
          position: absolute;
          top: 0; left: 0; right: 0;
          height: 3px;
        }
        .feature-card:nth-child(1)::after { background: #5EB882; }
        .feature-card:nth-child(2)::after { background: #3A7BD5; }
        .feature-card:nth-child(3)::after { background: #D4A73C; }
        .feature-card:hover { box-shadow: 0 12px 40px rgba(28,58,47,0.1); transform: translateY(-4px); }

        .feature-icon {
          width: 48px; height: 48px;
          border-radius: 12px;
          display: flex; align-items: center; justify-content: center;
          font-size: 1.4rem;
          margin-bottom: 20px;
        }
        .icon-green  { background: #E8F7EF; }
        .icon-blue   { background: #EBF2FD; }
        .icon-gold   { background: #FBF4E3; }

        .feature-card h3 {
          font-family: 'DM Serif Display', serif;
          font-size: 1.2rem;
          color: #1C3A2F;
          margin-bottom: 10px;
          font-weight: 400;
        }
        .feature-card p {
          font-size: 0.9rem;
          color: #6B6560;
          line-height: 1.7;
        }

        /* ── KEYS GRID ── */
        .keys-section {
          background: #1C3A2F;
          border-radius: 20px;
          padding: 48px 40px;
          color: #F0EDE6;
        }
        .keys-section .section-label { color: #7DD5A0; }
        .keys-section .section-title { color: #F0EDE6; margin-bottom: 32px; }
        .keys-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
          gap: 16px;
        }
        .key-item {
          display: flex;
          align-items: flex-start;
          gap: 12px;
          padding: 16px;
          background: rgba(255,255,255,0.06);
          border-radius: 12px;
          border: 1px solid rgba(255,255,255,0.08);
        }
        .key-dot {
          width: 8px; height: 8px;
          border-radius: 50%;
          background: #D4A73C;
          flex-shrink: 0;
          margin-top: 6px;
        }
        .key-item strong { font-size: 0.9rem; color: #F0EDE6; display: block; margin-bottom: 2px; font-weight: 600; }
        .key-item span   { font-size: 0.82rem; color: rgba(240,237,230,0.6); line-height: 1.5; }

        @media (max-width: 600px) {
          .hero { padding: 64px 20px 56px; }
          .keys-section { padding: 32px 20px; }
          .page-body { padding: 48px 16px 64px; }
        }
      `}</style>

      <div className="sac-root">
        <section className="hero">
          <h1 className="hero-title">SAC — <em>Système</em><br />d'Analyse Cacao</h1>
          <p className="hero-desc">Collectez, analysez et générez des rapports actionnables pour améliorer la qualité de production cacao.</p>
          <div className="hero-cta">
            <Link to="/login" className="btn-primary">→ Se connecter</Link>
            <Link to="/register" className="btn-secondary">Créer un compte</Link>
          </div>
        </section>
      </div>
    </>
  );
};

export default Home;
