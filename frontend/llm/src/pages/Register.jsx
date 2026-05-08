import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { register as registerApi } from '../api/authService';
import Spinner from '../components/Spinner';
import ErrorMessage from '../components/ErrorMessage';

const getErrorMessage = (err) => {
  if (err?.response) {
    const status = err.response.status;
    if (status === 401) return 'Email ou mot de passe incorrect';
    if (status === 404) return 'Endpoint introuvable (vérifier backend)';
    if (status === 500) return 'Erreur serveur';
    if (err.response.data?.detail) return err.response.data.detail;
    if (err.response.data?.message) return err.response.data.message;
    if (status === 400) return 'Données invalides';
    return 'Erreur inattendue, veuillez réessayer.';
  }
  if (err?.request) return 'Impossible de joindre le serveur';
  return 'Erreur inconnue, veuillez réessayer.';
};

const Register = () => {
  const [form, setForm] = useState({
    email: '',
    username: '',
    password: '',
    confirmPassword: '',
    full_name: '',
  });
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const navigate = useNavigate();

  const validate = () => {
    if (!form.email.trim()) return 'Email requis';
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(form.email)) return 'Email invalide';
    if (!form.full_name.trim()) return 'Nom complet requis';
    if (!form.username.trim()) return 'Nom d’utilisateur requis';
    if (!form.password) return 'Mot de passe requis';
    if (form.password.length < 8) return 'Le mot de passe doit contenir au moins 8 caractères';
    if (form.password !== form.confirmPassword) return 'La confirmation du mot de passe ne correspond pas';
    return '';
  };

  const handleChange = (e) => {
    setForm((prev) => ({ ...prev, [e.target.name]: e.target.value }));
    setError('');
    setSuccess('');
  };

  const onSubmit = async (e) => {
    e.preventDefault();
    const validationError = validate();
    if (validationError) {
      setError(validationError);
      return;
    }

    setLoading(true);
    setError('');
    setSuccess('');
    setStatus('Inscription en cours...');

    const payload = {
      email: form.email,
      username: form.username,
      full_name: form.full_name,
      password: form.password,
    };

    try {
      console.log('REGISTER DATA SENT:', payload);
      const response = await registerApi(payload);
      console.log('REGISTER RESPONSE:', response);
      setSuccess('Inscription réussie');
      setStatus('Inscription réussie');
      setTimeout(() => navigate('/login'), 1200);
    } catch (err) {
      console.log('REGISTER ERROR:', err.response?.data || err);
      const errorMessage = getErrorMessage(err);
      setError(errorMessage);
      setStatus(errorMessage);
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className='sac-root'>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=DM+Serif+Display:ital@0;1&family=DM+Sans:wght@300;400;500;600&display=swap');

        .sac-root {
          font-family: 'DM Sans', sans-serif;
          background: linear-gradient(135deg, #1C3A2F, #25603F);
          min-height: 100vh;
          width: 100%;
          color: #F0EDE6;
          display: grid;
          place-items: center;
          padding: 24px;
        }

        .auth-card {
          width: min(100%, 500px);
          background: #FCFBF8;
          border-radius: 22px;
          box-shadow: 0 20px 48px rgba(28, 58, 47, 0.14);
          border: 1px solid #EDE8E0;
          padding: 34px;
          position: relative;
        }

        .auth-title {
          font-family: 'DM Serif Display', serif;
          font-size: clamp(2rem, 4vw, 2.2rem);
          color: #1C3A2F;
          margin-bottom: 8px;
          text-align: left;
        }

        .auth-subtitle {
          color: #6B6560;
          margin-bottom: 24px;
          font-size: 0.98rem;
          line-height: 1.5;
        }

        .form-field {
          display: flex;
          flex-direction: column;
          gap: 8px;
        }

        .form-field + .form-field {
          margin-top: 12px;
        }

        .form-control {
          width: 100%;
          border: 1px solid #D8D4CA;
          border-radius: 10px;
          padding: 12px 14px;
          font-size: 1rem;
          outline: none;
          background: #ffffff;
          color: #0F172A;
        }

        .form-control::placeholder {
          color: #6B7280;
          opacity: 0.95;
        }

        .form-field label {
          color: #111827;
        }

        .password-wrapper {
          position: relative;
          display: flex;
          align-items: center;
        }

        .toggle-password {
          position: absolute;
          right: 12px;
          top: 50%;
          transform: translateY(-50%);
          border: 1px solid #7dd5a0;
          background: #fff;
          color: #136c47;
          width: 32px;
          height: 32px;
          border-radius: 8px;
          font-size: 1rem;
          display: flex;
          align-items: center;
          justify-content: center;
          cursor: pointer;
          box-shadow: 0 2px 6px rgba(16, 49, 39, 0.2);
        }

        .toggle-password:hover {
          background: #f3fdf5;
        }

        .status-message {
          background: #f0f9ff;
          border: 1px solid #2196f3;
          color: #0f3d81;
          padding: 12px;
          border-radius: 8px;
          font-weight: 700;
          margin-bottom: 12px;
          font-size: 0.95rem;
        }

        .form-control:focus {
          border-color: #7DD5A0;
          box-shadow: 0 0 0 3px rgba(125, 213, 160, 0.22);
        }

        .submit-btn {
          width: 100%;
          margin-top: 18px;
          background: #D4A73C;
          color: #1C3A2F;
          border: none;
          border-radius: 10px;
          padding: 12px 18px;
          font-weight: 700;
          cursor: pointer;
          transition: transform 0.2s, background 0.2s;
        }

        .submit-btn:hover {
          background: #c49830;
          transform: translateY(-1px);
        }

        .submit-btn:disabled {
          opacity: 0.6;
          cursor: not-allowed;
        }

        .secondary-link {
          color: #3A7BD5;
          text-decoration: none;
          font-weight: 600;
        }

        .secondary-link:hover {
          text-decoration: underline;
        }
      `}</style>

      <div className='auth-card'>
        <h1 className='auth-title'>Créer un compte</h1>
        <p className='auth-subtitle'>Créez un compte pour accéder à vos feedbacks, dashboards et rapports.</p>

        <form onSubmit={onSubmit}>
          <div className='form-field'>
            <label>Email</label>
            <input
              name='email'
              type='email'
              value={form.email}
              onChange={handleChange}
              className='form-control'
              placeholder='votre@email.com'
            />
          </div>

          <div className='form-field'>
            <label>Nom d’utilisateur</label>
            <input
              name='username'
              value={form.username}
              onChange={handleChange}
              className='form-control'
            />
          </div>

          <div className='form-field'>
            <label>Nom complet</label>
            <input
              name='full_name'
              value={form.full_name}
              onChange={handleChange}
              className='form-control'
            />
          </div>

          <div className='form-field password-field'>
            <label>Mot de passe</label>
            <div className='password-wrapper'>
              <input
                name='password'
                type={showPassword ? 'text' : 'password'}
                value={form.password}
                onChange={handleChange}
                className='form-control'
                placeholder='••••••••'
              />
              <button
                type='button'
                className='toggle-password'
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? 'Masquer mot de passe' : 'Afficher mot de passe'}
              >
                {showPassword ? '👁️' : '👁️‍🗨️'}
              </button>
            </div>
          </div>

          <div className='form-field password-field'>
            <label>Confirmer mot de passe</label>
            <div className='password-wrapper'>
              <input
                name='confirmPassword'
                type={showConfirmPassword ? 'text' : 'password'}
                value={form.confirmPassword}
                onChange={handleChange}
                className='form-control'
                placeholder='••••••••'
              />
              <button
                type='button'
                className='toggle-password'
                onClick={() => setShowConfirmPassword((prev) => !prev)}
                aria-label={showConfirmPassword ? 'Masquer confirmation' : 'Afficher confirmation'}
              >
                {showConfirmPassword ? '👁️' : '👁️‍🗨️'}
              </button>
            </div>
          </div>

          {status && <div className='status-message'>{status}</div>}
          {error && <ErrorMessage message={error} />}
          {success && <div className='bg-green-50 border border-green-200 text-green-700 p-3 rounded'>{success}</div>}

          <button type='submit' disabled={loading} className='submit-btn'>
            {loading ? <Spinner message='Inscription en cours...' /> : 'Créer mon compte'}
          </button>
        </form>

        <p className='auth-subtitle' style={{ marginTop: '16px', textAlign: 'center' }}>
          Déjà inscrit ? <Link className='secondary-link' to='/login'>Connexion</Link>
        </p>
      </div>
    </main>
  );
};

export default Register;


