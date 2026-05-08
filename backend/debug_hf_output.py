from app.services.llm_service import _build_expert_prompt, _evaluate_feedback_richness, _call_huggingface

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
prompt = _build_expert_prompt(feedback, [], richness)
print('PROMPT LEN', len(prompt))
print('PROMPT START')
print(prompt[:1000])
print('PROMPT END')
try:
    raw = _call_huggingface(prompt)
    print('RAW RESPONSE START')
    print(raw)
    print('RAW RESPONSE END')
except Exception as e:
    import traceback
    traceback.print_exc()
