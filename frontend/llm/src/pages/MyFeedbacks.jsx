import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./FeedbackPages.css";

const BASE_URL = "http://127.0.0.1:8000";

export default function MyFeedbacksPage() {
  const navigate = useNavigate();
  const [feedbacks, setFeedbacks] = useState([]);
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [deletingId, setDeletingId] = useState(null);

  const fetchFeedbacks = async (pageNumber = 1, append = false) => {
    setLoading(true);
    setError(null);
    const token = localStorage.getItem("access_token");

    try {
      const res = await fetch(`${BASE_URL}/api/feedbacks?page=${pageNumber}&limit=10`, {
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
      console.log('[MyFeedbacks] payload sample', data?.[0]);
      setFeedbacks((prev) => (append ? [...prev, ...(Array.isArray(data) ? data : [])] : (Array.isArray(data) ? data : [])));
      setHasMore(Array.isArray(data) && data.length === 10);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const deleteFeedback = async (feedbackId) => {
    const confirmed = window.confirm("Voulez-vous vraiment supprimer ce feedback ?");
    if (!confirmed) return;

    const token = localStorage.getItem("access_token");
    if (!token) {
      navigate("/login");
      return;
    }

    setDeletingId(feedbackId);
    setError(null);

    try {
      const res = await fetch(`${BASE_URL}/api/feedbacks/${encodeURIComponent(feedbackId)}`, {
        method: "DELETE",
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

      setFeedbacks((prev) => prev.filter((fb) => fb.id !== feedbackId));
      window.dispatchEvent(new Event("feedback-deleted"));
    } catch (err) {
      setError(err.message || "Erreur lors de la suppression du feedback.");
    } finally {
      setDeletingId(null);
    }
  };

  useEffect(() => {
    setPage(1);
    fetchFeedbacks(1, false);

    const listener = () => {
      setPage(1);
      fetchFeedbacks(1, false);
    };
    window.addEventListener("feedback-deleted", listener);
    window.addEventListener("feedback-updated", listener);

    return () => {
      window.removeEventListener("feedback-deleted", listener);
      window.removeEventListener("feedback-updated", listener);
    };
  }, []);

  useEffect(() => {
    const poll = setInterval(() => fetchFeedbacks(page, false), 30000);
    return () => clearInterval(poll);
  }, [page]);

  const loadMoreFeedbacks = () => {
    const nextPage = page + 1;
    setPage(nextPage);
    fetchFeedbacks(nextPage, true);
  };

  // Vérifie si une analyse existe sur le feedback
  const hasAnalysis = (fb) => {
    const status = String(fb.statut || fb.status || "").toLowerCase();
    if (status === "analysé") return true;
    if (!fb.analysis) return false;
    if (typeof fb.analysis === "object") return Object.keys(fb.analysis).length > 0;
    return fb.analysis.toString().trim() !== "";
  };

  const getFeedbackStatus = (fb) => {
    const analyzedIds = JSON.parse(localStorage.getItem("analyzed_feedback_ids") || "[]");
    const status = String(fb.statut || fb.status || "").toLowerCase();
    if (analyzedIds.includes(fb.id)) return "Analysé";
    if (status === "analysé") return "Analysé";
    if (hasAnalysis(fb)) return "Analysé";
    return "En attente";
  };

  if (loading) {
    return (
      <div className="fb-page fb-page--center">
        <p className="fb-loading-text">Chargement de vos feedbacks…</p>
      </div>
    );
  }

  return (
    <div className="fb-page">
      <div className="fb-page__header">
        <h1 className="fb-page__title">Mes Feedbacks</h1>
        <button
          className="fb-btn fb-btn--primary"
          onClick={() => navigate("/feedbacks/new")}
        >
          + Nouveau feedback
        </button>
      </div>

      {error && <div className="fb-alert fb-alert--error">{error}</div>}

      {!error && feedbacks.length === 0 && (
        <div className="fb-empty">
          <p>Aucun feedback enregistré.</p>
        </div>
      )}

      {feedbacks.length > 0 && (
        <>
          <div className="fb-table-wrapper">
            <table className="fb-table">
              <thead>
                <tr>
                  {/* Colonnes basées sur les champs retournés par GET /api/feedbacks */}
                  <th>Producteur</th>
                  <th>Texte</th>
                  <th>Région</th>
                  <th>Campagne</th>
                  <th>Production (kg)</th>
                  <th>Note qualité</th>
                  <th>Catégorie</th>
                  <th>Coopérative</th>
                  <th>Type fèves</th>
                  <th>Statut analyse</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {feedbacks.map((fb, idx) => (
                  <tr key={fb.id || idx} className="fb-table__row">
                    <td>{fb.producer_id}</td>
                    <td className="fb-table__text-cell">
                      <span className="fb-text-truncate">{fb.feedback_brut || fb.text}</span>
                    </td>
                    <td>{fb.region}</td>
                    <td>{fb.campagne !== undefined ? fb.campagne : fb.campaign}</td>
                    <td>{fb.production_kg}</td>
                    <td>{fb.note_qualite}</td>
                    <td>{fb.categorie_probleme || <span className="fb-muted">—</span>}</td>
                    <td>{fb.cooperative || <span className="fb-muted">—</span>}</td>
                    <td>{fb.type_feves || <span className="fb-muted">—</span>}</td>
                    <td>
                      {getFeedbackStatus(fb) === "Analysé" ? (
                        <span className="fb-badge fb-badge--analysed">Analysé</span>
                      ) : (
                        <span className="fb-badge fb-badge--pending">En attente</span>
                      )}
                    </td>
                    <td>
                      <button
                        type="button"
                        className="fb-btn fb-btn--danger fb-btn--sm"
                        onClick={() => deleteFeedback(fb.id)}
                        disabled={deletingId === fb.id}
                      >
                        {deletingId === fb.id ? "Suppression..." : "Supprimer"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {hasMore && (
            <div className="fb-load-more">
              <button className="fb-btn fb-btn--secondary" onClick={loadMoreFeedbacks} disabled={loading}>
                Charger plus de feedbacks
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}