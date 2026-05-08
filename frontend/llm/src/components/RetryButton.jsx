const RetryButton = ({ onRetry }) => (
  <button
    className='mt-3 px-4 py-2 bg-yellow-500 text-white rounded hover:bg-yellow-600 transition'
    onClick={onRetry}
  >
    Réessayer
  </button>
);

export default RetryButton;
