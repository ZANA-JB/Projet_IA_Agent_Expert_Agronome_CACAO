# Backend SAC - API de gestion des feedbacks cacao

## 1. Aperçu
Ce backend est un service FastAPI pour la collecte de feedbacks de producteurs de cacao, l’analyse NLP et la génération de rapports agricoles.

## 2. Architecture actuelle
- Framework : `FastAPI`
- Base de données : `MongoDB` via `motor.AsyncIOMotorClient`
- Authentification : JWT (`python-jose`)
- NLP / génération : Entropic si `ENTROPIC_API_KEY` configurée, sinon OpenAI/Claude, avec fallback dataset CSV SAC et règles métier
- Export PDF : `reportlab`
- Chargement dataset : `pandas`

Points d’entrée principaux :
- `backend/app/main.py`
- `backend/app/routers/auth.py`
- `backend/app/routers/feedback.py`
- `backend/app/routers/analysis.py`
- `backend/app/routers/reports.py`
- `backend/app/services/auth_service.py`
- `backend/app/services/feedback_service.py`
- `backend/app/services/analysis_service.py`
- `backend/app/services/llm_service.py`

## 3. Fonctionnement du LLM
Le backend utilise aujourd’hui `app/services/llm_service.py` pour analyser les feedbacks cacao et générer des rapports. Le flux effectif est le suivant :
1. Extraction du texte du feedback et des champs structurés (`text`, `categorie_probleme`, `region`, `note_qualite`, `cooperative`, `production_kg`, etc.).
2. Recherche de cas similaires dans le dataset SAC pour construire un contexte RAG.
3. Génération du rapport à partir de ce contexte métier et du feedback spécifique.
4. Priorité d’utilisation des APIs : Entropic si `ENTROPIC_API_KEY` est configurée, puis OpenAI si `OPENAI_API_KEY` est présente, enfin Claude si `ANTHROPIC_API_KEY` est disponible.
5. En l’absence de clé LLM, le service retombe sur un fallback basé sur le dataset SAC et des règles métier statiques.
6. Le résultat est ensuite validé et stocké dans `feedback.analysis` via `analysis_service.analyze_and_store()`.

### Attention : similarité des rapports
Le système est dynamique, mais il y a trois raisons pour lesquelles des rapports peuvent sembler trop proches :
- Les feedbacks contiennent souvent les mêmes mots-clés cacao (`humidité`, `moisissure`, `fermentation`, `stockage`), ce qui conduit à des recommandations similaires.
- Lorsque le LLM ne renvoie pas un JSON structuré lisible, le backend utilise un fallback conservateur (`_build_hf_report_from_raw_text()`), qui peut produire un modèle de rapport plus générique.
- Le pipeline d’extraction de recommandations de `_extract_recommendations_from_feedback()` est basé sur des règles métier fixes : si les deux feedbacks contiennent les mêmes thèmes, les recommandations seront très proches.

Cela signifie que le système prend bien en compte le contenu des feedbacks, mais que des résultats similaires sont possibles si les données d’entrée sont proches ou si le modèle retombe sur un comportement de secours.

### Nouveau comportement dynamique
- Le backend exécute maintenant des retries stricts lorsque la sortie LLM n'est pas un JSON valide.
- Aucun fallback générique complet n'est plus utilisé lorsque le modèle renvoie une réponse invalide : le système relance la génération avec un prompt simplifié.
- Les rapports incluent désormais des champs dynamiques : `priorite`, `impact_estime`, `recommandations_personnalisees_cooperative`.
- Les recommandations doivent explicitement référencer les champs du feedback : `region`, `production_kg`, `note_qualite`, `categorie_probleme`, `texte complet`.
- Le rapport final est donc beaucoup moins standardisé et beaucoup plus dépendant du contenu propre à chaque feedback.
- Les champs `benchmarks_comparaison`, `conclusion_finale`, `recommandations`, `actions_immediates`, `niveau_confiance` et `justification_confiance` sont désormais construits de façon dynamique 
- Un test de similarité existe désormais dans `backend/tests/test_llm_dynamic_similarity.py` pour vérifier que deux feedbacks distincts génèrent des rapports suffisamment différents.
- Lance le test avec : `python -m unittest tests.test_llm_dynamic_similarity.py` depuis le dossier `backend`.

**Limitations actuelles :**
- Les rapports n’étaient pas encore dynamiques et pouvaient reposer sur des cas similaires SAC plutôt que sur le feedback spécifique du producteur.
- Le pipeline précédent ne priorisait pas systématiquement les actions selon l’impact sur la productivité cacao.
- La personnalisation par producteur, région ou contexte local reste encore limitée.
- Le parsing JSON était fragile : il est maintenant renforcé mais le modèle peut toujours retourner des formats inattendus.

## 4. État actuel
- Route racine : `GET /` renvoie un message de bienvenue.
- Authentification : inscription (`POST /api/auth/register`) et connexion (`POST /api/auth/login`) fonctionnent.
- Feedbacks :
  - `POST /api/feedbacks` crée un feedback et déclenche une analyse en arrière-plan.
  - `GET /api/feedbacks` retourne les feedbacks de l’utilisateur connecté.
  - `GET /api/feedbacks/all` retourne tous les feedbacks.
- Analyse :
  - `GET /api/analysis/issues`
  - `GET /api/analysis/recommendations`
- Rapports :
  - `GET /api/reports/summary`
  - `GET /api/reports/summary/pdf`
  - `GET /api/reports/region`
  - `GET /api/reports/period`
  - `GET /api/reports/severity`
  - `GET /api/reports/production-impact`
  - `GET /api/production`
  - `GET /api/commercial`
  - `POST /api/generate-report`

## 5. Corrections prioritaires à implémenter
### 5.1 Lazy loading du modèle HuggingFace
- Objectif : le modèle `google/flan-t5-small` doit être chargé uniquement lors du premier appel d’analyse ou de génération.
- État actuel : `app/services/llm_service.py` contient déjà un mécanisme de lazy loading avec `_load_hf_model()` et `_model_loaded`.
- À valider : s’assurer qu’aucun chargement ne se produit au démarrage de l’application ou pendant l’import des modules.
- Impact : accélération du lancement de l’API, de la connexion, de l’inscription et de l’ouverture du dashboard.

### 4.2 Identifiant producteur unique et format de rapport
- Objectif : générer un identifiant producteur unique et séquentiel au format `p-XXX` pour l’interface, et afficher ce même numéro avec le préfixe `USER-XXX` dans les rapports PDF.
- État actuel : les IDs producteurs étaient parfois construits côté client (`NewFeedback.jsx`), ce qui pouvait provoquer des doublons si plusieurs sessions généraient le même `p-XXX`.
- Correction : le backend génère désormais un identifiant producteur atomique via la collection `counters` de MongoDB (`producer_seq`), et le frontend demande ce `p-XXX` avec `GET /api/feedbacks/producer-id`.
- Résultat attendu :
  - interface et feedbacks affichent `producer_id` au format `p-XXX`
  - rapports PDF affichent le même numéro sous la forme `USER-XXX`
  - les IDs producteurs sont séquentiels et uniques, même entre sessions différentes.

### 4.3 Visibilité globale des feedbacks
- Objectif : la page `Tous les Feedbacks` doit afficher les feedbacks de tous les utilisateurs.
- État actuel : le backend expose `GET /api/feedbacks/all` qui retourne tous les documents de feedback.
- Point d’attention : valider le frontend pour qu’il utilise bien cet endpoint et non `/api/feedbacks`.

### 4.4 Qualité des recommandations générées
- Objectif : éviter les hallucinations et produire des recommandations agricoles cohérentes et contextualisées au cacao.
- État actuel : `app/services/llm_service.py` construit un prompt structuré et tente de parser du JSON.
- Action recommandée : renforcer le prompt avec :
  - instructions explicites sur le format et le ton métier
  - contraintes de sortie strictes
  - exemples few-shot de feedbacks cacao / recommandations
  - validation JSON stricte avant stockage

## 6. Routes API principales
### Authentification
- `POST /api/auth/register`
- `POST /api/auth/login`

### Feedbacks
- `POST /api/feedbacks`
- `GET /api/feedbacks`
- `GET /api/feedbacks/all`
- `GET /api/feedbacks/producer-id`
- `DELETE /api/feedbacks/{feedback_id}`

### Analyse
- `GET /api/analysis/issues`
- `GET /api/analysis/recommendations`

### Rapports
- `GET /api/reports/summary`
- `GET /api/reports/summary/pdf`
- `GET /api/reports/region`
- `GET /api/reports/period`
- `GET /api/reports/severity`
- `GET /api/reports/production-impact`
- `GET /api/production`
- `GET /api/commercial`
- `POST /api/generate-report`

## 7. Dépendances
Liste extraite de `backend/requirements.txt` :
- fastapi
- uvicorn[standard]
- pydantic[email]
- sqlalchemy
- aiohttp
- psycopg2-binary
- python-dotenv
- httpx
- python-multipart
- pandas
- datasets
- torch
- accelerate
- transformers
- faiss-cpu
- motor
- passlib[bcrypt]
- python-jose[cryptography]
- pyjwt
- reportlab
- tiktoken

## 8. Installation et démarrage
```bash
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

Créer un fichier `.env` avec au minimum :
```env
MONGO_URL=mongodb://localhost:27017
DB_NAME=sac_feedback
JWT_SECRET=un_secret_tres_securise
HUGGINGFACE_MODEL=google/flan-t5-small
OPENAI_API_KEY= # optionnel
ENTROPIC_API_KEY= # optionnel
```

Démarrer le service :
```bash
python start_server.py
# ou
uvicorn app.main:app --reload --port 8000
```

## 9. Notes techniques
- `app/db/db_client.py` gère la connexion persistante à MongoDB.
- `app/services/auth_service.py` traite l’inscription, l’authentification et la génération JWT.
- `app/services/feedback_service.py` effectue l’upsert des feedbacks et stocke le champ `created_by`.
- `app/services/analysis_service.py` orchestre les appels vers le service LLM et la validation des résultats.
- `app/services/llm_service.py` est le cœur de la génération de recommandations et du prompt engineering.
- `app/main.py` configure CORS et crée des indexes MongoDB au démarrage.

## 10. Recommandations rapides
1. Consolider le lazy loading du modèle dans `app/services/llm_service.py`.
2. Remplacer l’UUID utilisateur par un identifiant auto-incrémenté dans `app/services/auth_service.py`.
3. Propager le code utilisateur unique dans chaque feedback dans `app/services/feedback_service.py`.
4. Vérifier que le frontend utilise `GET /api/feedbacks/all` pour la page globale.
5. Renforcer le prompt du modèle pour produire des sorties fiables et contextualisées au cacao.

- Oui, validé par test de basic route `GET /` et `GET /api/auth/register` (405); toutes les routes principales existent.
- Base MongoDB requise pour fonctionnement complet.
- Si `OPENAI_API_KEY` absent, utilisation HuggingFace local.

---

Ce README contient désormais l’essentiel demandé pour reprendre rapidement le projet et vérifier l’état.
