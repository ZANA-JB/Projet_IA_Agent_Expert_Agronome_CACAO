import importlib
import sys
from pathlib import Path
backend_root = Path(__file__).resolve().parent
sys.path.insert(0, str(backend_root))

import app.services.llm_service as llm_service
importlib.reload(llm_service)
from app.services.llm_service import _load_hf_model, _build_expert_prompt, _evaluate_feedback_richness, _truncate_prompt_for_hf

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
truncated = _truncate_prompt_for_hf(prompt, hf_pipeline)
print('compact', compact)
print('prompt len', len(prompt))
print('truncated len', len(truncated))
print('truncated token count', len(hf_pipeline['tokenizer'](truncated, truncation=False, padding=False)['input_ids']))
print('prompt tail:', truncated[-250:])

if isinstance(hf_pipeline, dict):
    tokenizer = hf_pipeline['tokenizer']
    model = hf_pipeline['model']
else:
    tokenizer = hf_pipeline.tokenizer
    model = hf_pipeline.model

inputs = tokenizer(truncated, return_tensors='pt', truncation=True, padding=True)
print('input shape', inputs['input_ids'].shape)
print('decoder_start_token_id', getattr(model.config, 'decoder_start_token_id', None))
print('eos_token_id', getattr(model.config, 'eos_token_id', None))
print('pad_token_id', getattr(tokenizer, 'pad_token_id', None))
print('bos_token_id', getattr(tokenizer, 'bos_token_id', None))
outputs = model.generate(**inputs, max_new_tokens=220, num_beams=4, early_stopping=True, return_dict_in_generate=True, output_scores=True)
print('outputs type', type(outputs))
print('seq shape', outputs.sequences.shape)
seq = outputs.sequences[0].tolist()
print('seq ids', seq)
print('seq tokens', repr(tokenizer.convert_ids_to_tokens(seq)))
print('decoded skip_special', repr(tokenizer.decode(seq, skip_special_tokens=True)))
print('decoded no_skip', repr(tokenizer.decode(seq, skip_special_tokens=False)))
print('decoded clean', repr(tokenizer.decode(seq, skip_special_tokens=True).strip()))
