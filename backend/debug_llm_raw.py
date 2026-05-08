import importlib
import sys
from pathlib import Path
backend_root = Path(__file__).resolve().parent
sys.path.insert(0, str(backend_root))

import app.services.llm_service as llm_service
importlib.reload(llm_service)
from app.services.llm_service import _load_hf_model, _call_huggingface, _build_expert_prompt, _evaluate_feedback_richness

feedback = {
    'text': "La campagne en cours a enregistré une augmentation notable de la production grâce à une pluviométrie favorable et à une meilleure organisation des producteurs au sein de la coopérative. Toutefois, la qualité des fèves est légèrement impactée par la présence d'impuretés et un tri insuffisant après récolte. Des efforts doivent être faits sur le contrôle qualité et la formation des producteurs pour améliorer la conformité aux standards d'exportation.",
    'categorie_probleme': 'Problème organisationnel (tri / contrôle qualité)',
    'region': 'cascades',
    'note_qualite': 2.5,
    'cooperative': 'Union des Producteurs de Banfora (UPB)',
    'campagne': '2024-2025',
    'variete': 'non précisée',
    'production_kg': 1200,
}
richness = _evaluate_feedback_richness(feedback['text'])
hf_pipeline = _load_hf_model()
compact = isinstance(hf_pipeline, dict) and hf_pipeline.get('type') == 'seq2seq'
prompt = _build_expert_prompt(feedback, [], richness, compact=compact)
print('compact', compact)
print('prompt len', len(prompt))
print('prompt sample:', prompt[:800])
print('prompt tail:', prompt[-400:])
if isinstance(hf_pipeline, dict):
    tok = hf_pipeline['tokenizer']
else:
    tok = hf_pipeline.tokenizer
encoded = tok(prompt, truncation=False, padding=False)
print('token count', len(encoded['input_ids']))
print('max length', getattr(tok, 'model_max_length', None))
print('raw prompt because truncated?')
try:
    raw = _call_huggingface(prompt)
    print('RAW RESPONSE:')
    print(repr(raw[:2000]))
    print('RAW LEN:', len(raw))
except Exception as e:
    print('ERROR:', e)
