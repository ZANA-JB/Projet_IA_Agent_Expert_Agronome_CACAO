import pathlib, sys, time
root = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(root))
from app.services import llm_service

fb = {
    'text': 'Des incohérences ont été observées dans la pesée des sacs de cacao et le stockage semble mal ventilé.',
    'categorie_probleme': 'moisissure',
    'region': 'centre-ouest',
    'campagne': '2025',
    'note_qualite': 2,
    'variete': 'Forastero',
    'cooperative': 'Coop A',
    'production_kg': 1200,
}
fb = llm_service._normalize_feedback_fields(fb)
richness = llm_service._evaluate_feedback_richness(fb['text'])
prompt = llm_service._build_compact_expert_prompt(fb, [], richness)
print('PROMPT LEN', len(prompt))
print(prompt[:1200])
print('---')
start = time.time()
raw = llm_service._call_mistral_sync(prompt)
print('DURATION', time.time() - start)
print('RAW TYPE', type(raw), 'LEN', len(raw) if raw else None)
print(raw[:2000] if raw else 'NO_RESPONSE')
