import { jsPDF } from 'jspdf';

const ExportPDFButton = ({ onDownload, data, filename = 'report.pdf' }) => {
  const handleClick = async () => {
    if (onDownload) {
      try {
        await onDownload();
        return;
      } catch (err) {
        // fallback
      }
    }

    if (data) {
      const doc = new jsPDF();
      doc.text('Rapport SAC', 10, 10);
      if (Array.isArray(data)) {
        data.forEach((line, index) => {
          doc.text(typeof line === 'string' ? line : JSON.stringify(line), 10, 20 + index * 8);
        });
      } else {
        doc.text(JSON.stringify(data, null, 2), 10, 20);
      }
      doc.save(filename);
    }
  };

  return (
    <button
      onClick={handleClick}
      className='px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-500'
    >
      Exporter PDF
    </button>
  );
};

export default ExportPDFButton;
