import sys
import pathlib
import asyncio

root = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(root))

from app.services import llm_service

feedback = {
    'text': 'Les fèves présentent de la moisissure après le stockage en silo. La coopérative n a pas ventilé correctement.',
    'categorie_probleme': 'moisissure',
    'region': 'centre-ouest',
    'campagne': '2025',
    'note_qualite': 2,
    'variete': 'Forastero',
    'cooperative': 'Coop A',
    'production_kg': 1200,
}

print('MISTRAL_API_URL =', llm_service.MISTRAL_API_URL)
print('MISTRAL_MODEL =', llm_service.MISTRAL_MODEL)

prompt = llm_service._build_mistral_prompt(feedback)
print('prompt len', len(prompt))

async def main():
    try:
        print('Calling _call_mistral_sync...')
        raw = llm_service._call_mistral_sync(prompt)
        print('raw type', type(raw))
        if isinstance(raw, str):
            print('raw len', len(raw))
            print('raw start:', raw[:1000])
        else:
            print('raw result:', raw)
    except Exception as e:
        import traceback
        traceback.print_exc()

asyncio.run(main())
