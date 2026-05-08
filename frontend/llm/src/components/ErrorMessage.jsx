const ErrorMessage = ({ message }) => {
  if (!message) return null;
  return (
    <div style={{
      backgroundColor: '#FFF5F5',
      border: '2px solid #F43F5E',
      color: '#991B1B',
      padding: '12px 14px',
      borderRadius: '10px',
      margin: '10px 0',
      display: 'flex',
      alignItems: 'center',
      gap: '8px',
      fontWeight: 700,
      animation: 'shake 0.2s ease-in-out',
      boxShadow: '0 0 0 3px rgba(244,63,94,0.16)',
    }}>
      <span role='img' aria-label='alerte'>⚠️</span>
      {message}
      <style>{`
        @keyframes shake {
          0% { transform: translateX(0); }
          25% { transform: translateX(-4px); }
          50% { transform: translateX(4px); }
          75% { transform: translateX(-4px); }
          100% { transform: translateX(0); }
        }
      `}</style>
    </div>
  );
};

export default ErrorMessage;
