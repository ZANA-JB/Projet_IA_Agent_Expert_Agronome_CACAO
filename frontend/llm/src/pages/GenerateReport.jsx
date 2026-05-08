import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { jsPDF } from 'jspdf';
import "./FeedbackPages.css";

const BASE_URL = "http://127.0.0.1:8000";

export default function GenerateReportPage() {
  const navigate = useNavigate();
  const [feedbacks, setFeedbacks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [report, setReport] = useState(null);
  const [reportLoading, setReportLoading] = useState(false);
  const [activeReportId, setActiveReportId] = useState(null);
  const [reportSourceFeedback, setReportSourceFeedback] = useState(null);
  const [reportMessage, setReportMessage] = useState(null);
  const token = localStorage.getItem("access_token");

  const normalizeReport = (input) => {
    if (!input) return null;
    let data = null;
    if (typeof input === "string") {
      data = { result: input };
    } else if (typeof input === "object") {
      data = input;
    } else {
      return null;
    }

    const fromData = data.resume_executif
      ? data
      : data.report
      ? data.report
      : data.result || data.text
      ? { text: data.result || data.text }
      : null;

    if (!fromData) return null;

    const result = {};
    if (fromData.resume_executif) result.resume_executif = fromData.resume_executif;
    if (fromData.analyse_feedbacks) result.analyse_feedbacks = fromData.analyse_feedbacks;
    if (fromData.problemes_cles) result.problemes_cles = fromData.problemes_cles;
    if (fromData.recommandations) result.recommandations = fromData.recommandations;
    if (fromData.plan_action) result.plan_action = fromData.plan_action;

    // support alternative keys
    if (!result.resume_executif && fromData.summary) result.resume_executif = fromData.summary;
    if (!result.analyse_feedbacks && fromData.analysis) result.analyse_feedbacks = fromData.analysis;
    if (!result.problemes_cles && fromData.issues) result.problemes_cles = fromData.issues;
    if (!result.recommandations && fromData.recommendations) result.recommandations = fromData.recommendations;
    if (!result.plan_action && fromData.action_plan) result.plan_action = fromData.action_plan;

    if (Object.keys(result).length === 0 && fromData.text) {
      result.analyse_feedbacks = fromData.text;
    }

    return Object.keys(result).length > 0 ? result : null;
  };

  const containsInvalidData = (text) => {
    if (typeof text !== 'string') return false;
    if (text.includes('%PDF')) return true;
    return /[\u0000-\u0008\u000E-\u001F]/.test(text);
  };

  const normalizeField = (field) => {
    if (field === null || field === undefined) return null;

    let content = '';
    if (Array.isArray(field)) {
      content = field.filter((item) => item !== null && item !== undefined).join(', ').trim();
    } else if (typeof field === 'string') {
      content = field.trim();
    } else {
      return null;
    }

    if (!content) return null;
    if (containsInvalidData(content)) return 'Donnée invalide retournée par le modèle.';
    return content;
  };

  const downloadReportPDF = (reportData, fb) => {
    if (!reportData || !fb) return;

    const now = new Date();
    const dateStr = now.toISOString().slice(0, 10);
    const filename = `rapport_sac_${fb.producer_id || 'unknown'}_${dateStr}.pdf`;

    const doc = new jsPDF();
    let y = 16;

    const regionValue = fb.region || 'Non renseignée';
    const campaignValue = fb.campaign || fb.campagne || 'Non renseignée';
    const feedbackText = fb.text ? fb.text.trim() : '';
    const problemesText = normalizeField(reportData.problemes_cles);
    const analyseText = normalizeField(reportData.analyse_feedbacks);
    const recoText = normalizeField(reportData.recommandations);
    const planText = normalizeField(reportData.plan_action);

    const recoPlanText = [recoText, planText]
      .filter((v) => v && !v.includes('Donnée invalide retournée par le modèle.'))
      .join('\n\n') || null;

    doc.setFontSize(16);
    doc.text('RAPPORT FEEDBACK SAC', 14, y);
    y += 8;
    doc.setFontSize(11);
    doc.text('────────────────────────────────────────', 14, y);
    y += 10;

    doc.setFontSize(11);
    doc.text(`Producteur : ${fb.producer_id || 'Non renseigné'}`, 14, y);
    y += 6;
    doc.text(`Région : ${regionValue} | Campagne : ${campaignValue}`, 14, y);
    y += 6;

    if (feedbackText) {
      const textLines = doc.splitTextToSize(`Texte du feedback : ${feedbackText}`, 182);
      y += 4;
      doc.text(textLines, 14, y);
      y += textLines.length * 6;
      y += 4;
    }

    const addSection = (title, content) => {
      if (!content) return;
      if (y > 250) { doc.addPage(); y = 16; }
      doc.setFontSize(13);
      doc.text(title, 14, y);
      y += 7;
      doc.setFontSize(11);
      const lines = doc.splitTextToSize(content, 182);
      doc.text(lines, 14, y);
      y += lines.length * 6;
      y += 4;
    };

    addSection('PROBLÈME CLÉ IDENTIFIÉ :', problemesText);
    const finalAnalyse = analyseText || (containsInvalidData(reportData.analyse_feedbacks) ? 'Donnée invalide retournée par le modèle.' : null);
    addSection('ANALYSE GÉNÉRÉE :', finalAnalyse);
    const recommendationsSection = recoPlanText && recoPlanText.trim() ? recoPlanText.trim() : null;
    addSection("RECOMMANDATIONS ET PLAN D'ACTION :", recommendationsSection);

    if (y > 260) { doc.addPage(); y = 16; }

    doc.save(filename);

    // marque comme analysé après génération du PDF
    setFeedbacks((prev) =>
      prev.map((item) =>
        item.id === fb.id
          ? { ...item, status: 'Analysé' }
          : item
      )
    );

    const analyzed = JSON.parse(localStorage.getItem('analyzed_feedback_ids') || '[]');
    const ids = new Set(analyzed);
    ids.add(fb.id);
    localStorage.setItem('analyzed_feedback_ids', JSON.stringify([...ids]));

    setReport(null);
    setReportSourceFeedback(null);
    setActiveReportId(null);
  };

  const fetchMyFeedbacks = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${BASE_URL}/api/feedbacks`, {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      if (res.status === 401) {
        localStorage.removeItem("access_token");
        navigate("/login");
        return;
      }

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Erreur ${res.status}`);
      }

      const data = await res.json();
      setFeedbacks(Array.isArray(data) ? data : []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchMyFeedbacks();
  }, []);

  const generateReportForFeedback = async (fbId) => {
    if (reportLoading) {
      return;
    }

    if (!token) {
      navigate("/login");
      return;
    }

    const fb = feedbacks.find((f) => f.id === fbId);
    if (!fb) {
      setError("Feedback introuvable.");
      return;
    }

    setReportLoading(true);
    setActiveReportId(fbId);
    setReportMessage("Analyse en cours par le modèle IA et génération du rapport. Cela peut prendre quelques instants, veuillez patienter...");
    setError(null);

    let controller;
    let timeoutId;

    const warningTimer = setTimeout(() => {
      if (reportLoading) {
        setReportMessage("L'analyse prend plus de temps que prévu. Cela peut durer jusqu'à 30 minutes.");
      }
    }, 30000);

    try {
      controller = new AbortController();
      timeoutId = setTimeout(() => controller.abort(), 2100000);

      const res = await fetch(`${BASE_URL}/api/generate-report`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          feedback_id: fb.id,
        }),
        signal: controller.signal,
      });

      if (res.status === 401) {
        localStorage.removeItem("access_token");
        localStorage.removeItem("token");
        navigate("/login");
        return;
      }

      if (!res.ok) {
        const text = await res.text().catch(() => "");
        let message = `Erreur ${res.status}`;
        try {
          const jsonErr = JSON.parse(text);
          message = jsonErr.detail || jsonErr.message || message;
        } catch {
          if (text) message = text;
        }
        throw new Error(message);
      }

      const blob = await res.blob();
      if (!blob || blob.size === 0) {
        throw new Error("Le fichier PDF est vide ou introuvable.");
      }

      const now = new Date();
      const dateStr = now.toISOString().slice(0, 10);
      const filename = `rapport_SAC_${fb.producer_id || fb.id || 'unknown'}_${dateStr}.pdf`;

      const fileURL = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = fileURL;
      link.setAttribute("download", filename);
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(fileURL);

      // Statut analysé après téléchargement réussi
      setFeedbacks((prev) =>
        prev.map((item) =>
          item.id === fb.id
            ? { ...item, status: "Analysé" }
            : item
        )
      );
      const analyzed = JSON.parse(localStorage.getItem("analyzed_feedback_ids") || "[]");
      const ids = new Set(analyzed);
      ids.add(fb.id);
      localStorage.setItem("analyzed_feedback_ids", JSON.stringify([...ids]));
      window.dispatchEvent(new Event("feedback-updated"));

      setReportMessage("Rapport téléchargé avec succès");
      setError(null);
    } catch (err) {
      if (err.name === 'AbortError') {
        setError("Le modèle met trop de temps à répondre. Réessayez.");
      } else {
        setError(err.message || "Erreur lors de la génération du rapport.");
      }
    } finally {
      clearTimeout(warningTimer);
      clearTimeout(timeoutId);
      setReportLoading(false);
      setActiveReportId(null);
      setTimeout(() => setReportMessage(null), 5000);
    }
  };

  const handlePrimaryButtonClick = async () => {
    if (!token) {
      navigate("/login");
      return;
    }

    setError(null);
    setReport(null);
    setReportLoading(true);

    try {
      const res = await fetch(`${BASE_URL}/api/summary/pdf`, {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      if (res.status === 401) {
        localStorage.removeItem("access_token");
        navigate("/login");
        return;
      }

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Erreur ${res.status}`);
      }

      const blob = await res.blob();
      if (!blob || blob.size === 0) throw new Error("Le fichier PDF est vide");

      const fileURL = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = fileURL;
      link.setAttribute("download", "rapport-summary.pdf");
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(fileURL);

      setReport({ downloaded: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setReportLoading(false);
    }
  };

  return (
    <div className="fb-page">
      <div className="fb-page__header">
        <h1 className="fb-page__title">Générer un rapport</h1>
      </div>

      {error && <div className="fb-alert fb-alert--error">{error}</div>}

      {reportLoading && reportMessage && (
        <div className="fb-alert fb-alert--info">{reportMessage}</div>
      )}

      {!reportLoading && report && reportSourceFeedback && (
        <div className="fb-report">
          <button
            className="fb-btn fb-btn--primary"
            type="button"
            onClick={() => downloadReportPDF(report, reportSourceFeedback)}
          >
            Télécharger le rapport PDF
          </button>
        </div>
      )}

      {!reportLoading && !report && reportMessage && !error && (
        <div className="fb-alert fb-alert--info">{reportMessage}</div>
      )}

      {reportLoading && <p className="fb-loading-text">Génération de rapport...</p>}

      {loading ? (
        <div className="fb-page fb-page--center">
          <p className="fb-loading-text">Chargement de vos feedbacks…</p>
        </div>
      ) : feedbacks.length === 0 ? (
        <div className="fb-empty">
          <p>Veuillez enregistrer un feedback avant de pouvoir générer un rapport.</p>
          <button
            className="fb-btn fb-btn--primary"
            onClick={() => navigate("/feedbacks/new")}
          >
            Soumettre un feedback
          </button>
        </div>
      ) : (
        <div className="fb-table-wrapper" style={{ marginTop: "1.25rem" }}>
          <table className="fb-table">
            <thead>
              <tr>
                <th>Producteur</th>
                <th>Texte</th>
                <th>Région</th>
                <th>Campagne</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {feedbacks.map((fb, index) => (
                <tr key={fb.id ? fb.id : `feedback-${index}`} className="fb-table__row">
                  <td>{fb.producer_id}</td>
                  <td className="fb-table__text-cell">
                    <span className="fb-text-truncate">{fb.feedback_brut || fb.text}</span>
                  </td>
                  <td>{fb.region || "—"}</td>
                  <td>{fb.campagne || fb.campaign || "—"}</td>
                  <td>
                    <button
                      type="button"
                      className="fb-btn fb-btn--primary fb-btn--sm"
                      onClick={() => generateReportForFeedback(fb.id)}
                      disabled={reportLoading || activeReportId === fb.id}
                    >
                      {activeReportId === fb.id ? "Analyse en cours..." : "Générer rapport"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}


    </div>
  );
}