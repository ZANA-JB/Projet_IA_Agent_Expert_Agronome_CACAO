import os
from app.services import llm_service

os.environ['HUGGINGFACE_MODEL'] = 'google/flan-t5-small'
print('Loading model...')
pipeline = llm_service._load_hf_model()
print('Pipeline type:', type(pipeline), getattr(pipeline, 'task', None), getattr(pipeline, 'model', None))

feedback_data = {
    'text': 'La campagne en cours a enregistré une augmentation notable de la production grâce à une pluviométrie favorable et à une meilleure organisation des producteurs au sein de la coopérative. Toutefois, la qualité des fèves est légèrement impactée par la présence d’impuretés et un tri insuffisant après récolte. Des efforts doivent être faits sur le contrôle qualité et la formation des producteurs pour améliorer la conformité aux standards d’exportation.',
    'categorie_probleme': 'Problème organisationnel (tri / contrôle qualité)',
    'region': 'cascades',
    'campagne': '2024 – 2025',
    'note_qualite': 2.5,
    'variete': 'non précisée',
    'cooperative': 'Union des Producteurs de Banfora (UPB)',
    'production_kg': None,
}
richness = llm_service._evaluate_feedback_richness(feedback_data['text'])
prompt = llm_service._build_expert_prompt(feedback_data, [], richness, compact=True)
print('Prompt length tokens approximation:', len(prompt))
print(prompt)
print('--- end prompt ---')

try:
    result = llm_service._call_huggingface(prompt)
    print('Result output:')
    print(result)
    parsed = llm_service._parse_llm_response(result, feedback_data, richness)
    print('Parsed output:')
    print(parsed)
except Exception as exc:
    print('Exception during call:', exc)
