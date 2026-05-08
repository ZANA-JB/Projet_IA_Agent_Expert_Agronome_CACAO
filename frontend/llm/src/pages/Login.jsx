import { useState, useContext } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import AuthContext from '../context/AuthContext';
import { login as loginApi } from '../api/authService';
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
    return 'Erreur inattendue, veuillez réessayer.';
  }

  if (err?.request) return 'Impossible de joindre le serveur';
  return 'Erreur inconnue, veuillez réessayer.';
};

const Login = () => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [emailReadOnly, setEmailReadOnly] = useState(true);
  const [passwordReadOnly, setPasswordReadOnly] = useState(true);
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [status, setStatus] = useState('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const { login } = useContext(AuthContext);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!email.trim() || !password.trim()) {
      setError('Email et mot de passe requis');
      setStatus('');
      return;
    }

    setLoading(true);
    setError('');
    setStatus('Connexion en cours…');

    const data = { username: email, password };
    try {
      console.log('LOGIN DATA SENT:', data);
      const response = await loginApi(email, password);
      console.log('LOGIN RESPONSE:', response);
      if (response?.data?.access_token) {
        login(response.data.access_token);
        setEmail('');
        setPassword('');
        setStatus('Connexion réussie. Redirection en cours...');
        navigate('/dashboard');
      } else {
        setError('Impossible de se connecter, vérifiez les identifiants.');
        setStatus('');
      }
    } catch (err) {
      console.log('LOGIN ERROR:', err.response?.data || err);
      const message = getErrorMessage(err);
      setError(message);
      setStatus('');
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
          width: min(100%, 420px);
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

        .form-control::placeholder {
          color: #4B5563;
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
        <h1 className='auth-title'>Connexion</h1>
        <p className='auth-subtitle'>Connectez-vous pour accéder à vos feedbacks, tableaux de bord et rapports.</p>

        <form onSubmit={handleSubmit}>
          <div className='form-field'>
            <label>Email</label>
            <input
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              onFocus={() => setEmailReadOnly(false)}
              readOnly={emailReadOnly}
              autoComplete='off'
              type='email'
              className='form-control'
              placeholder='votre@email.com'
            />
          </div>
          <div className='form-field password-field'>
            <label>Mot de passe</label>
            <div className='password-wrapper'>
              <input
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                onFocus={() => setPasswordReadOnly(false)}
                readOnly={passwordReadOnly}
                autoComplete='new-password'
                type={showPassword ? 'text' : 'password'}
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

          {status && <div className='status-message'>{status}</div>}
          {error && <ErrorMessage message={error} />}

          <button type='submit' disabled={loading} className='submit-btn'>
            {loading ? <Spinner message='Connexion en cours...' /> : 'Se connecter'}
          </button>
        </form>

        <p className='auth-subtitle' style={{ marginTop: '16px', textAlign: 'center' }}>
          Pas encore de compte ? <Link className='secondary-link' to='/register'>Créer un compte</Link>
        </p>
      </div>
    </main>
  );
};

export default Login;

