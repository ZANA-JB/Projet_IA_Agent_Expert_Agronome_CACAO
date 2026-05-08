from pydantic import BaseModel, Field, ConfigDict
from typing import Optional
from datetime import datetime

class FeedbackIn(BaseModel):
    producer_id: str
    categorie_probleme: Optional[str] = None
    text: str = Field(..., example="La fermentation n'est pas bonne, beaucoup trop humide.")
    feedback_brut: Optional[str] = None
    date: Optional[datetime] = None
    quantity: Optional[float] = None
    # informations supplémentaires (peuvent provenir du CSV d'origine)
    region: Optional[str] = None
    campagne: Optional[str] = Field(None, alias="campaign")
    cooperative: Optional[str] = None
    type_feves: Optional[str] = None
    production_kg: Optional[float] = None

    note_qualite: Optional[float] = None
    user_code: Optional[str] = None
    created_by: Optional[str] = None

    model_config = ConfigDict(populate_by_name=True)

class FeedbackOut(FeedbackIn):
    id: str
    created_at: datetime
    date_creation: datetime = Field(..., alias="created_at")
    statut: str = "en_attente"
    analysis: Optional[dict] = None
    analysis_id: Optional[str] = None

    model_config = ConfigDict(populate_by_name=True, json_encoders={})
