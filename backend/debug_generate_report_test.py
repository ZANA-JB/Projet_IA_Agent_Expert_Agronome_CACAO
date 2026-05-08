import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from app.services import llm_service, pdf_service

feedback_data = {
    'text': 'Humidité élevée constatée dans le lot de fèves, certaines fèves présentent des traces de moisissure, fermentation irrégulière observée.',
    'categorie_probleme': 'humidité',
    'region': 'ouest',
    'campagne': '2026-04',
    'note_qualite': 2.0,
    'variete': 'non précisée',
    'cooperative': 'abc',
    'production_kg': 500.0,
    'producer_id': 'USER-002',
}

report = llm_service.generate_report_sync(feedback_data)
print('REPORT KEYS:', sorted(report.keys()))
print('\nresume_executif:')
print(report.get('resume_executif'))
print('\nanalysis:')
print(report.get('analyse_detaillee'))
print('\nrecommandations:')
print(report.get('recommandations'))
print('\nactions:')
print(report.get('actions'))
print('\nconfidence:')
print(report.get('niveau_confiance'))

pdf_bytes = pdf_service.create_feedback_report_pdf(feedback_data, report)
with open('debug_generated_report.pdf', 'wb') as f:
    f.write(pdf_bytes)
print('\nPDF written: debug_generated_report.pdf length', len(pdf_bytes))
