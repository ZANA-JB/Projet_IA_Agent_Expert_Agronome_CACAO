import pathlib, sys, time, requests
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
prompt = llm_service._build_mistral_prompt(fb)
print('PROMPT LEN', len(prompt))
print('PROMPT START')
print(prompt[:1200])
print('PROMPT END')

payload = {
    'model': llm_service.MISTRAL_MODEL,
    'messages': [{'role': 'user', 'content': prompt}],
    'temperature': 0.0,
    'max_tokens': 640,
    'stream': False,
}
url = llm_service.MISTRAL_API_URL
print('URL', url)
start = time.time()
r = requests.post(url, json=payload, timeout=(10,900))
print('STATUS', r.status_code)
print('ET', time.time() - start)
print('HEADERS', r.headers.get('Content-Type'))
print('BODYSTART')
print(r.text[:4000])
print('BODYEND')
