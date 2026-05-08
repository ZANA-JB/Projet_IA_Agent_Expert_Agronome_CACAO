import pathlib
import sys
import asyncio
import time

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

async def main():
    try:
        start = time.time()
        report = await llm_service.analyze_feedback(feedback)
        duration = time.time() - start
        print('duration', duration)
        print('type', type(report))
        print('keys', list(report.keys())[:20])
        print('resume_executif:', report.get('resume_executif', '')[:500])
    except Exception as e:
        import traceback
        traceback.print_exc()

asyncio.run(main())
