import asyncio
import re
import unittest

from app.services import llm_service


def _normalize_text(value: str) -> set[str]:
    return set(re.findall(r"\w+", (value or "").lower()))


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def report_similarity(report_a: dict, report_b: dict) -> float:
    fields = ["resume_executif", "analyse_detaillee"]
    score_sum = 0.0
    count = 0

    for field in fields:
        tokens_a = _normalize_text(report_a.get(field, ""))
        tokens_b = _normalize_text(report_b.get(field, ""))
        score_sum += _jaccard(tokens_a, tokens_b)
        count += 1

    for collection in ["points_critiques", "recommandations", "actions", "actions_immediates"]:
        items_a = report_a.get(collection, []) or []
        items_b = report_b.get(collection, []) or []
        text_a = " ".join(str(item.get("action") if isinstance(item, dict) else item) for item in items_a)
        text_b = " ".join(str(item.get("action") if isinstance(item, dict) else item) for item in items_b)
        score_sum += _jaccard(_normalize_text(text_a), _normalize_text(text_b))
        count += 1

    return score_sum / count if count else 0.0


class TestLLMDynamicReportSimilarity(unittest.TestCase):
    def setUp(self):
        self.feedback_1 = {
            "text": "Humidité excessive dans le lot, stockage humide, qualité 2/5, région Ouest.",
            "categorie_probleme": "stockage",
            "region": "Ouest",
            "note_qualite": 2,
            "cooperative": "Coopérative Ouest",
            "production_kg": 1800,
            "variete": "Forastero",
            "campagne": "2026",
        }
        self.feedback_2 = {
            "text": "Production 1200 kg, fermentation irrégulière et rendement faible en région Sud.",
            "categorie_probleme": "fermentation",
            "region": "Sud",
            "note_qualite": 3,
            "cooperative": "Coopérative Sud",
            "production_kg": 1200,
            "variete": "Trinitario",
            "campagne": "2026",
        }

    def test_prompt_includes_required_fields(self):
        richness = llm_service._evaluate_feedback_richness(self.feedback_1["text"])
        prompt = llm_service._build_expert_prompt(self.feedback_1, [], richness)
        self.assertIn("Catégorie signalée", prompt)
        self.assertIn("région", prompt.lower())
        self.assertIn("production_kg", prompt)
        self.assertIn("note_qualite", prompt)
        self.assertIn("recommandations_personnalisees_cooperative", prompt)

    def test_reports_are_not_overly_similar(self):
        try:
            report_1 = asyncio.run(llm_service.analyze_feedback(self.feedback_1))
            report_2 = asyncio.run(llm_service.analyze_feedback(self.feedback_2))
        except Exception as exc:
            self.skipTest(f"LLM non disponible ou environnement non prêt : {exc}")

        if any(
            "Aucune sortie JSON exploitable" in report.get("avertissement", "")
            for report in (report_1, report_2)
        ):
            self.skipTest(
                "LLM local n'a pas renvoyé de JSON exploitable ; la vérification de similarité est désactivée."
            )

        similarity = report_similarity(report_1, report_2)
        self.assertLess(similarity, 0.6, f"Rapports trop similaires ({similarity:.2f})")
        self.assertNotEqual(report_1.get("cause_probable"), report_2.get("cause_probable"))
        self.assertNotEqual(report_1.get("priorite"), report_2.get("priorite"))
        self.assertNotEqual(report_1.get("impact_estime"), report_2.get("impact_estime"))


if __name__ == "__main__":
    unittest.main()
