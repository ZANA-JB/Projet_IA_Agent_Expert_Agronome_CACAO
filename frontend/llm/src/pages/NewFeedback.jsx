import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import "./FeedbackPages.css";

const BASE_URL = "http://127.0.0.1:8000";

const INITIAL_FORM = {
  text: "",
  region: "",
  campaign: "",
  production_kg: "",
  note_qualite: "",
  categorie_probleme: "",
  cooperative: "",
  type_feves: "",
};

const formatProducerId = (producerId) => {
  if (!producerId || typeof producerId !== 'string') return null;
  const normalized = producerId.trim().toLowerCase();
  const match = normalized.match(/^p-(\d{1,3})$/);
  if (match) return `p-${match[1].padStart(3, '0')}`;
  const numberOnly = normalized.replace(/[^\d]/g, '');
  if (!numberOnly) return null;
  return `p-${numberOnly.padStart(3, '0')}`;
};

const findNextProducerId = (feedbacks) => {
  if (!Array.isArray(feedbacks) || feedbacks.length === 0) return 'p-001';

  const values = feedbacks
    .map((fb) => fb.producer_id)
    .filter(Boolean)
    .map((id) => {
      const m = String(id).trim().toLowerCase().match(/^p-(\d{1,})$/);
      return m ? parseInt(m[1], 10) : NaN;
    })
    .filter((n) => !Number.isNaN(n));

  const max = values.length ? Math.max(...values) : 0;
  return `p-${String(max + 1).padStart(3, '0')}`;
};

export default function NewFeedbackPage() {
  const navigate = useNavigate();
  const [form, setForm] = useState(INITIAL_FORM);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [campaignError, setCampaignError] = useState(null);
  const [success, setSuccess] = useState(false);

  const handleChange = (e) => {
    const { name, value } = e.target;
    setForm((prev) => ({ ...prev, [name]: value }));
    if (name === "campaign") {
      setCampaignError(null);
    }
  };

  const isValidCampaignFormat = (value) => {
    return /^\d{4}-(0[1-9]|1[0-2])$/.test(String(value || "").trim());
  };

  const ensureProducerId = async (authToken) => {
    const saved = localStorage.getItem("producer_id");
    const fromStorage = formatProducerId(saved);
    if (fromStorage) return fromStorage;

    if (!authToken) throw new Error("Token manquant, reconnectez-vous.");

    const res = await fetch(`${BASE_URL}/api/feedbacks/producer-id`, {
      method: "GET",
      headers: { Authorization: `Bearer ${authToken}` },
    });

    if (res.status === 401) {
      localStorage.removeItem("access_token");
      localStorage.removeItem("token");
      navigate("/login");
      throw new Error("Session expirée");
    }
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `Erreur ${res.status}`);
    }

    const data = await res.json();
    const nextProducer = formatProducerId(data.producer_id);
    if (!nextProducer) {
      throw new Error("Impossible de générer un ID producteur valide.");
    }

    localStorage.setItem("producer_id", nextProducer);
    return nextProducer;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setSuccess(false);
    setLoading(true);

    try {
      if (!isValidCampaignFormat(form.campaign)) {
        const errorMessage = "Format requis : YYYY-MM (exemple : 2025-01)";
        setCampaignError(errorMessage);
        setError(errorMessage);
        return;
      }
      const token = localStorage.getItem("access_token") || localStorage.getItem("token");
      const producer_id = await ensureProducerId(token);
      if (!producer_id) {
        throw new Error("Impossible de déterminer l'ID producteur.");
      }

      const payload = {
        producer_id,
        text: form.text,
        feedback_brut: form.text,
        region: form.region,
        campagne: form.campaign,
        production_kg: parseFloat(form.production_kg),
        note_qualite: parseFloat(form.note_qualite),
      };

      if (form.categorie_probleme) payload.categorie_probleme = form.categorie_probleme;
      if (form.cooperative) payload.cooperative = form.cooperative;
      if (form.type_feves) payload.type_feves = form.type_feves;

      const res = await fetch(`${BASE_URL}/api/feedbacks`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(payload),
      });

      if (res.status === 401) {
        localStorage.removeItem("access_token");
        localStorage.removeItem("token");
        navigate("/login");
        return;
      }
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Erreur ${res.status}`);
      }

      setForm(INITIAL_FORM);
      setSuccess(true);
      setTimeout(() => setSuccess(false), 3000);
      await res.json().catch(() => ({}));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fb-page">
      <div className="fb-card">
        <h1 className="fb-card__title">Nouveau Feedback</h1>

        {success && (
          <div className="fb-alert fb-alert--success">
            Feedback soumis avec succès. Vous pouvez en soumettre un autre ou consulter vos feedbacks.
          </div>
        )}

        {error && (
          <div className="fb-alert fb-alert--error">{error}</div>
        )}

        <form className="fb-form" onSubmit={handleSubmit}>

          {/* === CHAMPS OBLIGATOIRES selon README === */}

          <div className="fb-field">
            <label className="fb-field__label">
              Texte du feedback <span className="req">*</span>
            </label>
            <textarea
              className="fb-field__input fb-field__textarea"
              name="text"
              value={form.text}
              onChange={handleChange}
              placeholder="Décrivez les observations : humidité, fermentation, qualité…"
              rows={4}
              required
            />
          </div>

          <div className="fb-form__row">
            <div className="fb-field">
              <label className="fb-field__label">
                Région <span className="req">*</span>
              </label>
              <input
                className="fb-field__input"
                type="text"
                name="region"
                value={form.region}
                onChange={handleChange}
                placeholder="ex : Ouest"
                required
              />
            </div>

            <div className="fb-field">
              <label className="fb-field__label">
                Campagne <span className="req">*</span>
              </label>
              <input
                className="fb-field__input"
                type="text"
                name="campaign"
                value={form.campaign}
                onChange={handleChange}
                placeholder="ex : 2025-01"
                required
              />
              {campaignError && (
                <div style={{ color: '#b91c1c', marginTop: 6, fontSize: 13 }}>
                  Format requis : YYYY-MM (exemple : 2025-01)
                </div>
              )}
            </div>
          </div>

          <div className="fb-form__row">
            <div className="fb-field">
              <label className="fb-field__label">
                Production (kg) <span className="req">*</span>
              </label>
              <input
                className="fb-field__input"
                type="number"
                name="production_kg"
                value={form.production_kg}
                onChange={handleChange}
                placeholder="ex : 500"
                min="0"
                step="0.1"
                required
              />
            </div>

            <div className="fb-field">
              <label className="fb-field__label">
                Note qualité (0 – 5) <span className="req">*</span>
              </label>
              <input
                className="fb-field__input"
                type="number"
                name="note_qualite"
                value={form.note_qualite}
                onChange={handleChange}
                placeholder="ex : 3.5"
                min="0"
                max="5"
                step="0.5"
                required
              />
            </div>
          </div>

          {/* === CHAMPS OPTIONNELS selon README === */}

          <div className="fb-form__row">
            <div className="fb-field">
              <label className="fb-field__label">Catégorie du problème</label>
              <input
                className="fb-field__input"
                type="text"
                name="categorie_probleme"
                value={form.categorie_probleme}
                onChange={handleChange}
                placeholder="ex : fermentation, humidité"
              />
            </div>

            <div className="fb-field">
              <label className="fb-field__label">Coopérative</label>
              <input
                className="fb-field__input"
                type="text"
                name="cooperative"
                value={form.cooperative}
                onChange={handleChange}
                placeholder="Nom de la coopérative"
              />
            </div>

            <div className="fb-field">
              <label className="fb-field__label">Type de fèves</label>
              <input
                className="fb-field__input"
                type="text"
                name="type_feves"
                value={form.type_feves}
                onChange={handleChange}
                placeholder="ex : Forastero, Criollo"
              />
            </div>
          </div>

          <div className="fb-form__actions">
            <button
              type="button"
              className="fb-btn fb-btn--ghost"
              onClick={() => navigate("/feedbacks/mine")}
              disabled={loading}
            >
              Annuler
            </button>
            <button
              type="submit"
              className="fb-btn fb-btn--primary"
              disabled={loading || success}
            >
              {loading ? "Envoi en cours…" : "Soumettre le feedback"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}