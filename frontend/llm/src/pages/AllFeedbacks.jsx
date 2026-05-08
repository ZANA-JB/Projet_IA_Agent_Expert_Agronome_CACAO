import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./FeedbackPages.css";

const BASE_URL = "http://127.0.0.1:8000";

// Filtres exacts selon README 5.3 : region, cooperative, categorie_probleme, note_qualite, campagne
const EMPTY_FILTERS = {
  region: "",
  cooperative: "",
  categorie_probleme: "",
  note_qualite: "",
  campaign: "",
};

export default function AllFeedbacksPage() {
  const navigate = useNavigate();
  const [feedbacks, setFeedbacks] = useState([]);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [analysisModal, setAnalysisModal] = useState(null);

  const fetchAllFeedbacks = async (pageNumber = 1, append = false, queryFilters = null) => {
    setLoading(true);
    setError(null);
    const token = localStorage.getItem("access_token");

    const activeFilters = queryFilters || filters;
    const queryParams = new URLSearchParams();
    queryParams.set("page", String(pageNumber));
    queryParams.set("limit", "20");
    if (activeFilters.region) queryParams.set("region", activeFilters.region);
    if (activeFilters.cooperative) queryParams.set("cooperative", activeFilters.cooperative);
    if (activeFilters.categorie_probleme) queryParams.set("categorie_probleme", activeFilters.categorie_probleme);
    if (activeFilters.campaign) queryParams.set("campagne", activeFilters.campaign);
    if (activeFilters.note_qualite !== "") queryParams.set("note_qualite", String(activeFilters.note_qualite));

    try {
      const res = await fetch(`${BASE_URL}/api/feedbacks/all?${queryParams.toString()}`, {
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
      console.log('[AllFeedbacks] payload sample', data?.[0]);
      setFeedbacks((prev) => (append ? [...prev, ...(Array.isArray(data) ? data : [])] : (Array.isArray(data) ? data : [])));
      setHasMore(Array.isArray(data) && data.length === 20);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setPage(1);
    fetchAllFeedbacks(1, false);
    const listener = () => {
      setPage(1);
      fetchAllFeedbacks(1, false);
    };
    window.addEventListener("feedback-deleted", listener);
    window.addEventListener("feedback-updated", listener);

    return () => {
      window.removeEventListener("feedback-deleted", listener);
      window.removeEventListener("feedback-updated", listener);
    };
  }, []);

  useEffect(() => {
    const poll = setInterval(() => fetchAllFeedbacks(page, false, filters), 30000);
    return () => clearInterval(poll);
  }, [page, filters]);

  const loadMoreFeedbacks = () => {
    const nextPage = page + 1;
    setPage(nextPage);
    fetchAllFeedbacks(nextPage, true);
  };

  const handleFilterChange = (e) => {
    const { name, value } = e.target;
    const nextFilters = { ...filters, [name]: value };
    setFilters(nextFilters);
    setPage(1);
    fetchAllFeedbacks(1, false, nextFilters);
  };

  const resetFilters = () => {
    setFilters(EMPTY_FILTERS);
    setPage(1);
    fetchAllFeedbacks(1, false, EMPTY_FILTERS);
  };

  const visibleFeedbacks = feedbacks;

  if (loading) {
    return (
      <div className="fb-page fb-page--center">
        <p className="fb-loading-text">Chargement de tous les feedbacks…</p>
      </div>
    );
  }

  return (
    <div className="fb-page">
      <div className="fb-page__header">
        <h1 className="fb-page__title">Tous les Feedbacks</h1>
        <span className="fb-page__count">
          {visibleFeedbacks.length} feedbacks chargés
        </span>
      </div>

      {/* Filtres stricts selon README 5.3 */}
      <div className="fb-filters">
        <input
          className="fb-field__input"
          type="text"
          name="region"
          placeholder="Région"
          value={filters.region}
          onChange={handleFilterChange}
        />
        <input
          className="fb-field__input"
          type="text"
          name="cooperative"
          placeholder="Coopérative"
          value={filters.cooperative}
          onChange={handleFilterChange}
        />
        <input
          className="fb-field__input"
          type="text"
          name="categorie_probleme"
          placeholder="Catégorie problème"
          value={filters.categorie_probleme}
          onChange={handleFilterChange}
        />
        <input
          className="fb-field__input"
          type="text"
          name="campaign"
          placeholder="Campagne"
          value={filters.campaign}
          onChange={handleFilterChange}
        />
        <input
          className="fb-field__input"
          type="number"
          name="note_qualite"
          placeholder="Note min."
          value={filters.note_qualite}
          min="0"
          max="5"
          step="0.5"
          onChange={handleFilterChange}
        />
        <button className="fb-btn fb-btn--ghost" onClick={resetFilters}>
          Réinitialiser
        </button>
      </div>

      {error && <div className="fb-alert fb-alert--error">{error}</div>}

      {!error && visibleFeedbacks.length === 0 && (
        <div className="fb-empty">
          <p>Aucun feedback ne correspond aux filtres.</p>
        </div>
      )}

      {visibleFeedbacks.length > 0 && (
        <div className="fb-table-wrapper">
          <table className="fb-table">
            <thead>
              <tr>
                {/* Colonnes : tous les champs retournés */}
                <th>Producteur</th>
                <th>Région</th>
                <th>Coopérative</th>
                <th>Campagne</th>
                <th>Production (kg)</th>
                <th>Note qualité</th>
                <th>Catégorie</th>
                <th>Type fèves</th>
              </tr>
            </thead>
            <tbody>
              {visibleFeedbacks.map((fb, idx) => (
                <tr key={fb.id || idx} className="fb-table__row">
                  <td>{fb.producer_id}</td>
                  <td>{fb.region}</td>
                  <td>{fb.cooperative || <span className="fb-muted">—</span>}</td>
                  <td>{fb.campagne !== undefined ? fb.campagne : fb.campaign}</td>
                  <td>{fb.production_kg}</td>
                  <td>{fb.note_qualite}</td>
                  <td>{fb.categorie_probleme || <span className="fb-muted">—</span>}</td>
                  <td>{fb.type_feves || <span className="fb-muted">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {hasMore && (
            <div className="fb-load-more">
              <button className="fb-btn fb-btn--secondary" onClick={loadMoreFeedbacks} disabled={loading}>
                Charger plus de feedbacks
              </button>
            </div>
          )}
        </div>
      )}

      {/* Modal analyse — projection `analysis` pour debug selon README */}
      {analysisModal && (
        <div className="fb-modal-overlay" onClick={() => setAnalysisModal(null)}>
          <div className="fb-modal" onClick={(e) => e.stopPropagation()}>
            <div className="fb-modal__header">
              <h3>Analyse — {analysisModal.producer_id}</h3>
              <button className="fb-modal__close" onClick={() => setAnalysisModal(null)}>✕</button>
            </div>
            <div className="fb-modal__body">
              <pre className="fb-pre">
                {JSON.stringify(analysisModal.analysis, null, 2)}
              </pre>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}