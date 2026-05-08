// src/pages/Dashboard.jsx
// Correction complète : styles inline (pas de custom Tailwind colors), layout garanti

import { useState, useEffect, useCallback, useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  LineChart, Line, CartesianGrid, PieChart, Pie, Cell, Legend,
} from "recharts";
import Spinner from "../components/Spinner";
import RetryButton from "../components/RetryButton";
import { getIssues, getRecommendations } from "../api/analysisService";
import { getAllFeedbacks } from "../api/feedbackService";
import { getRegion, getPeriod, getSummary } from "../api/reportService";

/* ─── Palette couleurs centralisée ─── */
const C = {
  primary:     "#006c4a",
  primaryLight:"#e8f5ef",
  accent:      "#3fb687",
  danger:      "#ba1a1a",
  dangerLight: "#ffdad6",
  warning:     "#a43a3a",
  bg:          "#f8f9ff",
  surface:     "#ffffff",
  surfaceLow:  "#f1f5f9",
  border:      "#e2e8f0",
  textMain:    "#0b1c30",
  textMuted:   "#64748b",
  sidebar:     "#f1f5f9",
};

const PIE_COLORS = ["#ba1a1a", "#f59e0b", "#006c4a", "#3b82f6", "#8b5cf6"];

/* ─── Helpers ─── */
const today = () => new Date().toISOString().split("T")[0];
const daysAgo = (n) => {
  const d = new Date(); d.setDate(d.getDate() - n);
  return d.toISOString().split("T")[0];
};

/** Normalise n'importe quelle réponse en tableau exploitable */
function toArray(raw) {
  if (!raw) return [];
  if (Array.isArray(raw)) {
    if (raw.length > 0 && Array.isArray(raw[0]) && raw[0].length >= 2) {
      return raw
        .map(([k, v]) => ({ label: String(k), count: Number(v) || 0 }))
        .filter(item => item && item.label);
    }
    return raw
      .map(item => {
        if (Array.isArray(item) && item.length >= 2) {
          return { label: String(item[0]), count: Number(item[1]) || 0 };
        }
        if (item && typeof item === "object") return item;
        if (typeof item === "string") return { label: item, count: 0 };
        if (typeof item === "number") return { label: String(item), count: 0 };
        return null;
      })
      .filter(Boolean);
  }
  if (typeof raw === "object") {
    // essaie les clés connues
    for (const k of ["data","items","results","feedbacks","list"]) {
      if (Array.isArray(raw[k])) return toArray(raw[k]);
    }
    return Object.entries(raw).map(([k, v]) => ({ label: k, count: Number(v) || 0 }));
  }
  return [];
}

/** Normalise une réponse en texte lisible (jamais de JSON brut) */
function toText(raw) {
  if (!raw) return null;
  if (typeof raw === "string" && raw.trim()) return raw.trim();
  if (typeof raw === "number") return String(raw);

  if (Array.isArray(raw)) {
    const lines = raw.map((item) => {
      if (typeof item === "string") return item;
      if (typeof item === "object" && item !== null) {
        if (item.region || item.producer_id || item.name) {
          const name = item.region ?? item.producer_id ?? item.name;
          const feedbacks = item.feedback_count ?? item.count ?? item.production_kg ?? item.value ?? 0;
          const qualite = item.avg_qualite ?? item.quality ?? null;
          let text = `${name} — ${feedbacks} feedbacks`;
          if (qualite !== null && qualite !== undefined) text += ` — qualité moy. ${qualite}`;
          return text;
        }
        const nonIdEntries = Object.entries(item)
          .filter(([k, v]) => k !== "_id" && v !== null && v !== undefined);
        if (nonIdEntries.length > 0) {
          return nonIdEntries.map(([k, v]) => `${k} ${v}`).join(" — ");
        }
        return JSON.stringify(item);
      }
      return String(item);
    }).filter(Boolean);
    return lines.join("\n");
  }

  if (typeof raw === "object") {
    for (const k of ["synthese", "summary", "text", "description", "message", "content"]) {
      if (typeof raw[k] === "string" && raw[k].trim()) return raw[k].trim();
    }
    const lines = Object.entries(raw)
      .filter(([k, v]) => k !== "_id" && v !== null && v !== undefined && typeof v !== "object")
      .map(([k, v]) => `${k} : ${v}`);
    if (lines.length > 0) return lines.join("\n");

    if (Array.isArray(raw)) {
      return toText(raw);
    }

    return null;
  }

  return null;
}

/** Extrait une string lisible depuis un item issues/recommendations */
function itemLabel(item) {
  if (!item) return null;
  if (Array.isArray(item)) {
    if (item.length >= 1 && typeof item[0] !== 'object') return String(item[0]);
    if (item.length >= 2 && typeof item[1] !== 'object') return `${item[0]} (${item[1]})`;
    return JSON.stringify(item);
  }
  if (typeof item === "string") return item;
  return item.issue ?? item.problem ?? item.categorie ?? item.category
    ?? item.recommendation ?? item.text ?? item.action ?? item.name
    ?? item.label ?? JSON.stringify(item);
}

/** Extrait le count depuis un item */
function itemCount(item) {
  if (!item) return 0;
  if (Array.isArray(item)) {
    if (item.length >= 2) return Number(item[1] ?? 0);
    return 0;
  }
  if (typeof item !== "object") return 0;
  return Number(item.count ?? item.occurrences ?? item.frequency ?? item.nb ?? 0);
}

/* ─── Sous-composants ─── */
function Card({ children, style = {}, borderLeft }) {
  return (
    <div style={{
      background: C.surface,
      borderRadius: 12,
      padding: 24,
      boxShadow: "0 1px 4px rgba(0,0,0,0.07)",
      borderLeft: borderLeft ? `4px solid ${borderLeft}` : undefined,
      ...style,
    }}>
      {children}
    </div>
  );
}

function CardHeader({ label, icon }) {
  return (
    <div style={{ display:"flex", justifyContent:"space-between", alignItems:"flex-start", marginBottom:12 }}>
      <span style={{ fontSize:11, fontWeight:700, color:C.textMuted, textTransform:"uppercase", letterSpacing:"0.08em" }}>
        {label}
      </span>
      <span style={{ fontSize:18 }}>{icon}</span>
    </div>
  );
}

function WidgetState({ loading, error, onRetry, empty, emptyMsg, children }) {
  if (loading) return <div style={{ display:"flex", justifyContent:"center", padding:32 }}><Spinner /></div>;
  if (error)   return (
    <div style={{ textAlign:"center", padding:16 }}>
      <p style={{ color:C.danger, fontSize:13, marginBottom:8 }}>Erreur de chargement</p>
      <RetryButton onRetry={onRetry} />
    </div>
  );
  if (empty)   return <p style={{ color:C.textMuted, fontSize:13, padding:8 }}>{emptyMsg || "Aucune donnée"}</p>;
  return children;
}

function TextWidget({ data, loading, error, onRetry }) {
  const text = toText(data);
  return (
    <WidgetState loading={loading} error={error} onRetry={onRetry} empty={!text} emptyMsg="Données non disponibles">
      <div style={{
        background: C.surfaceLow, borderRadius:8, padding:16,
        fontSize:13, color:C.textMuted, lineHeight:1.6,
        maxHeight:160, overflowY:"auto", whiteSpace:"pre-line",
      }}>
        {text}
      </div>
    </WidgetState>
  );
}

/* ─── Composant Principal ─── */
export default function Dashboard() {

  const [feedbackState, setFeedbackState] = useState({ data: [], loading: false, error: null });
  const [issuesState, setIssuesState] = useState({ data: [], loading: false, error: null });
  const [recsState, setRecsState] = useState({ data: [], loading: false, error: null });
  const [regionState, setRegionState] = useState({ data: [], loading: false, error: null });
  const [periodState, setPeriodState] = useState({ data: [], loading: false, error: null });
  const [summaryState, setSummaryState] = useState({ data: null, loading: false, error: null });

  const [startDate, setStartDate] = useState(daysAgo(30));
  const [endDate, setEndDate] = useState(today());

  const navigate = useNavigate();
  const handleLogout = () => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("token");
    navigate("/login");
  };

  const getErrorMessage = (err) => {
    if (!err) return "Erreur inconnue";
    if (err.response && err.response.data && err.response.data.detail) return err.response.data.detail;
    return err.message || String(err);
  };

  const fetchDashboardData = useCallback(async () => {
    setFeedbackState({ data: [], loading: true, error: null });
    setIssuesState({ data: [], loading: true, error: null });
    setRecsState({ data: [], loading: true, error: null });
    setRegionState({ data: [], loading: true, error: null });
    setPeriodState({ data: [], loading: true, error: null });
    setSummaryState({ data: null, loading: true, error: null });

    try {
      const [fbRes, issuesRes, recsRes, regionRes, periodRes, summaryRes] = await Promise.allSettled([
        getAllFeedbacks(),
        getIssues(),
        getRecommendations(),
        getRegion(),
        getPeriod(startDate, endDate),
        getSummary(),
      ]);

      if (fbRes.status === 'fulfilled') setFeedbackState({ data: fbRes.value, loading: false, error: null });
      else setFeedbackState({ data: [], loading: false, error: getErrorMessage(fbRes.reason) });

      if (issuesRes.status === 'fulfilled') setIssuesState({ data: issuesRes.value, loading: false, error: null });
      else setIssuesState({ data: [], loading: false, error: getErrorMessage(issuesRes.reason) });

      if (recsRes.status === 'fulfilled') setRecsState({ data: recsRes.value, loading: false, error: null });
      else setRecsState({ data: [], loading: false, error: getErrorMessage(recsRes.reason) });

      if (regionRes.status === 'fulfilled') setRegionState({ data: regionRes.value, loading: false, error: null });
      else setRegionState({ data: [], loading: false, error: getErrorMessage(regionRes.reason) });

      if (periodRes.status === 'fulfilled') setPeriodState({ data: periodRes.value, loading: false, error: null });
      else setPeriodState({ data: [], loading: false, error: getErrorMessage(periodRes.reason) });

      if (summaryRes.status === 'fulfilled') setSummaryState({ data: summaryRes.value, loading: false, error: null });
      else setSummaryState({ data: null, loading: false, error: getErrorMessage(summaryRes.reason) });

    } catch (globalErr) {
      console.error('Erreur globale Dashboard:', globalErr);
      const errMessage = getErrorMessage(globalErr);
      setFeedbackState(s => ({ ...s, loading: false, error: errMessage }));
      setIssuesState(s => ({ ...s, loading: false, error: errMessage }));
      setRecsState(s => ({ ...s, loading: false, error: errMessage }));
      setRegionState(s => ({ ...s, loading: false, error: errMessage }));
      setPeriodState(s => ({ ...s, loading: false, error: errMessage }));
      setSummaryState(s => ({ ...s, loading: false, error: errMessage }));
    }
  }, [startDate, endDate, navigate]);

  useEffect(() => { fetchDashboardData(); }, [fetchDashboardData]);

  useEffect(() => {
    const listener = () => fetchDashboardData();
    window.addEventListener("feedback-deleted", listener);
    window.addEventListener("feedback-updated", listener);
    return () => {
      window.removeEventListener("feedback-deleted", listener);
      window.removeEventListener("feedback-updated", listener);
    };
  }, [fetchDashboardData]);

  useEffect(() => {
    const poll = setInterval(fetchDashboardData, 30000);
    return () => clearInterval(poll);
  }, [fetchDashboardData]);


  /* ─── Données normalisées ─── */
  const feedbacksData = Array.isArray(feedbackState.data) ? feedbackState.data : [];
  const issuesList = Array.isArray(issuesState.data) ? issuesState.data : [];

  const recsList = Array.isArray(recsState.data)
    ? recsState.data
    : (Array.isArray(recsState.data?.recommendations)
      ? recsState.data.recommendations
      : []);

  const renderedRecommendations = recsList;

  const regionArr = Array.isArray(regionState.data)
    ? regionState.data.map(r => ({ region: r.region || r._id || 'Non renseignée', count: Number(r.count || r.value || 0) }))
    : [];

  const periodArr = toArray(periodState.data).map(p => ({
    date: p._id ?? p.date ?? p.label ?? '?',
    count: Number(p.count || p.value || 0),
  }));

  const totalFeedbacks = feedbacksData.length || (summaryState.data?.total_feedback ?? 0);

  const setRange = (days) => { setStartDate(daysAgo(days)); setEndDate(today()); };


  /* ─── Styles layout ─── */
  const S = {
    wrapper:  { display:"flex", minHeight:"100vh", background:C.bg, fontFamily:"system-ui, sans-serif" },
    sidebar:  { width:240, minWidth:240, height:"100vh", position:"sticky", top:0, background:C.sidebar,
                borderRight:`1px solid ${C.border}`, display:"flex", flexDirection:"column", flexShrink:0 },
    sidebarFooter: { padding:"12px 16px", borderTop:`1px solid ${C.border}` },
    main:     { flex:1, minWidth:0, padding:"28px 32px", display:"flex", flexDirection:"column", gap:24 },
    sideTitle:{ padding:"20px 20px 8px", borderBottom:`1px solid ${C.border}` },
    navLink:  { display:"block", padding:"10px 16px", borderRadius:8, fontSize:14,
                color:C.textMain, textDecoration:"none", margin:"2px 8px",
                transition:"background .15s" },
    navActive:{ background:C.primaryLight, color:C.primary, fontWeight:700 },
    sectionTitle: { fontSize:16, fontWeight:700, color:C.textMain, marginBottom:4 },
    grid3:    { display:"grid", gridTemplateColumns:"repeat(auto-fit, minmax(240px, 1fr))", gap:20 },
    grid2:    { display:"grid", gridTemplateColumns:"repeat(auto-fit, minmax(320px, 1fr))", gap:20 },
    kpiVal:   { fontSize:36, fontWeight:800, color:C.primary, lineHeight:1.1, marginBottom:4 },
    kpiSub:   { fontSize:12, color:C.textMuted },
    badge:    { display:"inline-flex", alignItems:"center", gap:6, background:C.primaryLight,
                color:C.primary, padding:"3px 10px", borderRadius:999, fontSize:11, fontWeight:700 },
    dot:      { width:7, height:7, borderRadius:"50%", background:C.primary,
                animation:"pulse 2s ease-in-out infinite" },
  };

  return (
    <>
      <style>{`
        @keyframes pulse { 0%,100%{opacity:1;transform:scale(1)} 50%{opacity:.4;transform:scale(1.3)} }
        a.nav-item:hover { background: ${C.primaryLight}; }
        @media(max-width:768px){ .sidebar-d{ display:none!important; } }
      `}</style>

      <div style={S.wrapper}>

        {/* ════════ SIDEBAR ════════ */}
        <aside className="sidebar-d" style={S.sidebar}>
          <div style={S.sideTitle}>
            <div style={{ fontSize:16, fontWeight:800, color:C.textMain }}>Feedback Hub</div>
            <div style={{ fontSize:11, color:C.textMuted, marginTop:2 }}>Dashboard</div>
          </div>
          <nav style={{ padding:"12px 0", flex:1 }}>
            {[
              { to:"/dashboard",       label:"Dashboard",           active:true },
              { to:"/feedbacks/new",   label:"Nouveau feedback" },
              { to:"/feedbacks",       label:"Mes feedbacks" },
              { to:"/feedbacks/all",   label:"Tous les feedbacks" },
              { to:"/report/generate", label:"Générer rapport" },
            ].map(({ to, label, active }) => (
              <Link key={to} to={to} className="nav-item"
                style={{ ...S.navLink, ...(active ? S.navActive : {}) }}>
                {label}
              </Link>
            ))}
          </nav>
          <div style={S.sidebarFooter}>
            <button onClick={handleLogout}
              style={{
                ...S.navLink,
                width:"100%",
                textAlign:"left",
                background:"transparent",
                border:"1px solid #f7aaab",
                color:C.danger,
                fontWeight:700,
                cursor:"pointer",
              }}>
              Déconnexion
            </button>
          </div>
        </aside>

        {/* ════════ MAIN ════════ */}
        <main style={S.main}>

          {/* ── Header ── */}
          <div style={{ display:"flex", justifyContent:"space-between", alignItems:"center", flexWrap:"wrap", gap:12 }}>
            <div style={{ display:"flex", alignItems:"center", gap:12 }}>
              <h1 style={{ fontSize:24, fontWeight:800, color:C.textMain, margin:0 }}>System Overview</h1>
              <span style={S.badge}>
                <span style={S.dot} />
                Données en direct
              </span>
            </div>
            <button onClick={fetchDashboardData} style={{ padding:"8px 14px", borderRadius:8, border:"1px solid #006c4a", background:C.primary, color:"#fff", cursor:"pointer", fontWeight:700 }}>
              Rafraîchir
            </button>
          </div>

          {/* ════ KPI CARDS ════ */}
          <div style={S.grid3}>

            {/* Total Feedbacks */}
            <Card borderLeft={C.primary}>
              <CardHeader label="Total Feedbacks" icon="💬" />
              <WidgetState loading={feedbackState.loading} error={feedbackState.error} onRetry={fetchDashboardData}
                empty={totalFeedbacks === 0} emptyMsg="Aucun feedback pour l'instant">
                <div style={S.kpiVal}>{totalFeedbacks}</div>
                <div style={S.kpiSub}>Mis à jour : {new Date().toLocaleDateString("fr-FR")}</div>
              </WidgetState>
            </Card>

            {/* Top Issues */}
            <Card borderLeft={C.danger}>
              <CardHeader label="Top Issues" icon="⚠️" />
              <WidgetState loading={issuesState.loading} error={issuesState.error} onRetry={fetchDashboardData}
                empty={issuesList.length === 0} emptyMsg="Aucun problème détecté">
                <ul style={{ margin:0, paddingLeft:18, color:C.textMain, fontSize:14 }}>
                  {issuesList.map((issue, idx) => (
                    <li key={`issue-${idx}`}>
                      {issue.categorie_probleme || issue._id || "Inconnu"} ({issue.count || 0})
                    </li>
                  ))}
                </ul>
              </WidgetState>
            </Card>

            {/* Recommandations */}
            <Card borderLeft={C.accent}>
              <CardHeader label="Recommandations" icon="💡" />
              <WidgetState loading={recsState.loading} error={recsState.error} onRetry={fetchDashboardData}
                empty={renderedRecommendations.length === 0} emptyMsg="Aucune recommandation disponible">
                <div style={{ marginBottom:10, fontSize:12, color:C.textMuted }}>
                  Consultez le rapport détaillé pour les recommandations actionnables complètes.
                </div>
                <ul style={{ margin:0, paddingLeft:18, color:C.textMain, fontSize:14 }}>
                  {renderedRecommendations.map((rec, idx) => (
                    <li key={`rec-${idx}`}>{rec}</li>
                  ))}
                </ul>
              </WidgetState>
            </Card>
          </div>

          {/* ════ GRAPHIQUES LIGNE 1 : Region + Severity ════ */}
          <div style={{ display:"grid", gridTemplateColumns:"2fr 1fr", gap:20 }}>

            {/* Région BarChart */}
            <Card>
              <div style={{ display:"flex", justifyContent:"space-between", alignItems:"center", marginBottom:16 }}>
                <div>
                  <div style={S.sectionTitle}>Densité de feedbacks par région</div>
                  <div style={S.kpiSub}>Nombre de feedbacks par région</div>
                </div>
                {regionState.error && <RetryButton onRetry={fetchDashboardData} />}
              </div>
              <WidgetState loading={regionState.loading} error={regionState.error} onRetry={fetchDashboardData}
                empty={regionArr.length === 0} emptyMsg="Aucune donnée régionale">
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={regionArr} margin={{ top:5, right:10, left:-20, bottom:5 }}>
                    <XAxis dataKey="region" tick={{ fontSize:11, fill:C.textMuted }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fontSize:11, fill:C.textMuted }} axisLine={false} tickLine={false}
                      domain={[0, 'dataMax + 1']}
                      allowDecimals={false}
                      tickCount={Math.min(6, (Math.max(1, Math.max(...regionArr.map(r => Number(r.count || 0)))) + 1))}
                      label={{ value: 'Nombre de feedbacks', angle: -90, position: 'insideLeft', fill: C.textMuted, style: { fontSize: 12 } }}
                    />
                    <Tooltip contentStyle={{ background:"#fff", border:`1px solid ${C.border}`, borderRadius:8, fontSize:12 }} />
                    <Bar dataKey="count" fill={C.primary} radius={[4,4,0,0]} maxBarSize={48} name="Retours" />
                  </BarChart>
                </ResponsiveContainer>
              </WidgetState>
            </Card>

          </div>


        </main>
      </div>

      {/* FAB → Nouveau feedback */}
      <Link to="/feedbacks/new"
        style={{ position:"fixed", bottom:28, right:28, width:52, height:52,
                 background:C.primary, color:"#fff", borderRadius:"50%", border:"none",
                 display:"flex", alignItems:"center", justifyContent:"center",
                 fontSize:26, boxShadow:"0 4px 16px rgba(0,108,74,0.35)",
                 textDecoration:"none", zIndex:50, transition:"transform .15s" }}
        title="Nouveau feedback"
        onMouseEnter={e => e.currentTarget.style.transform="scale(1.1)"}
        onMouseLeave={e => e.currentTarget.style.transform="scale(1)"}>
        +
      </Link>
    </>
  );
}