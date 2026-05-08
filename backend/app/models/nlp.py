from pydantic import BaseModel, Field
from typing import List, Optional

class NLPAnalysis(BaseModel):
    categorie_probleme: Optional[str] = None
    severite: Optional[str] = None
    points_critiques_extraits: Optional[List[str]] = None
    recommandations: Optional[List[str]] = None
    rapport_auto: Optional[str] = None
    tache_nlp: Optional[str] = None

    class Config:
        extra = "allow"
        json_schema_extra = {
            "example": {
                "categorie_probleme": "fermentation",
                "severite": "haute",
                "points_critiques_extraits": [
                    "trop d'humidité",
                    "manque de controle de temperature"
                ],
                "recommandations": [
                    "sécher plus longtemps",
                    "améliorer ventilation"
                ],
                "rapport_auto": "analyse automatique générique",
                "tache_nlp": "extraction"
            }
        }
