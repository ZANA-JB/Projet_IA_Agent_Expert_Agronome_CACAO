import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import AuthGuard from './components/AuthGuard';
import Home from './pages/Home';
import Register from './pages/Register';
import Login from './pages/Login';
import Profile from './pages/Profile';
import NewFeedback from './pages/NewFeedback';
import MyFeedbacks from './pages/MyFeedbacks';
import AllFeedbacks from './pages/AllFeedbacks';
import Dashboard from './pages/Dashboard';
import GenerateReport from './pages/GenerateReport';
import NotFound from './pages/NotFound';
import './App.css';

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <div className='min-h-screen'>
          <Routes>
            <Route path='/' element={<Home />} />
            <Route path='/home' element={<Home />} />
            <Route path='/register' element={<Register />} />
            <Route path='/login' element={<Login />} />
            <Route path='/profile' element={<AuthGuard><Profile /></AuthGuard>} />
            <Route path='/feedbacks/new' element={<AuthGuard><NewFeedback /></AuthGuard>} />
            <Route path='/feedbacks' element={<AuthGuard><MyFeedbacks /></AuthGuard>} />
            <Route path='/feedbacks/all' element={<AuthGuard><AllFeedbacks /></AuthGuard>} />
            <Route path='/dashboard' element={<AuthGuard><Dashboard /></AuthGuard>} />
            <Route path='/report/generate' element={<AuthGuard><GenerateReport /></AuthGuard>} />
            <Route path='*' element={<Navigate to='/home' replace />} />
          </Routes>
        </div>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;

