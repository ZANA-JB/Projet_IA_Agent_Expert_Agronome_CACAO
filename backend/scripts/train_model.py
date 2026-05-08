"""Fine-tuning complet d'un modèle seq2seq (flan-t5-small) sur le dataset cacao.

Usage:
    python scripts/train_model.py --mode finetune [--output_dir PATH] [--num_train_epochs N]
    python scripts/train_model.py --mode raggenerate
    python scripts/train_model.py --mode evaluate

Les options de finetuning permettent de modifier le répertoire de sortie,
le nombre d'époques, la taille de batch et le taux d'apprentissage.
"""

import os
import json
import argparse
import logging
import pandas as pd

from pathlib import Path
from datasets import Dataset

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Chemins
# ─────────────────────────────────────────────
BASE_DIR    = Path(__file__).resolve().parent.parent
DATA_PATH   = BASE_DIR / "sac_nlp_dataset_qualite_cacao.csv"
JSONL_PATH  = BASE_DIR / "sac_labels.jsonl"
OUTPUT_DIR  = BASE_DIR / "models" / "flan-t5-cacao"

# ─────────────────────────────────────────────
# Modèle de base recommandé (seq2seq instructible)
# ─────────────────────────────────────────────
BASE_MODEL  = os.getenv("HUGGINGFACE_MODEL", "google/flan-t5-small")


# ─────────────────────────────────────────────
# 1. Chargement des données
# ─────────────────────────────────────────────
def load_csv() -> pd.DataFrame:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Dataset introuvable : {DATA_PATH}")
    df = pd.read_csv(DATA_PATH)
    logger.info(f"Dataset chargé : {len(df)} lignes, colonnes : {list(df.columns)}")
    return df


def load_jsonl_dataset() -> Dataset:
    """Charge le JSONL généré par prepare_jsonl.py."""
    if not JSONL_PATH.exists():
        raise FileNotFoundError(f"JSONL introuvable : {JSONL_PATH} — exécutez prepare_jsonl.py d'abord.")
    ds = Dataset.from_json(str(JSONL_PATH))
    logger.info(f"Dataset JSONL chargé : {len(ds)} exemples")
    logger.info(f"Premier exemple : {ds[0]}")
    return ds


# ─────────────────────────────────────────────
# 2. Préparation du prompt (input → output)
# ─────────────────────────────────────────────
PROMPT_TEMPLATE = (
    "Analyse ce feedback qualité cacao et retourne un JSON avec les clés "
    "categorie_probleme, severite, points_critiques_extraits, recommandations, rapport_auto, tache_nlp.\n"
    "Feedback: {input}"
)


def build_prompt(example: dict) -> dict:
    """Construit la paire (input_text, target_text) pour le fine-tuning."""
    input_text  = PROMPT_TEMPLATE.format(input=example.get("input", ""))
    # Le label attendu doit être un JSON string dans votre JSONL
    target_text = example.get("output", example.get("label", ""))
    if isinstance(target_text, dict):
        target_text = json.dumps(target_text, ensure_ascii=False)
    return {"input_text": input_text, "target_text": str(target_text)}


# ─────────────────────────────────────────────
# 3. Tokenisation
# ─────────────────────────────────────────────
def tokenize_dataset(ds: Dataset, tokenizer, max_input=512, max_target=256):
    """Tokenise les paires (input, target) pour le Trainer HuggingFace."""

    def tokenize_fn(batch):
        model_inputs = tokenizer(
            batch["input_text"],
            max_length=max_input,
            padding="max_length",
            truncation=True
        )
        with tokenizer.as_target_tokenizer():
            labels = tokenizer(
                batch["target_text"],
                max_length=max_target,
                padding="max_length",
                truncation=True
            )
        # Remplace les padding tokens dans les labels par -100 (ignorés dans la loss)
        labels["input_ids"] = [
            [(t if t != tokenizer.pad_token_id else -100) for t in label]
            for label in labels["input_ids"]
        ]
        model_inputs["labels"] = labels["input_ids"]
        return model_inputs

    ds = ds.map(build_prompt)
    return ds.map(tokenize_fn, batched=True, remove_columns=ds.column_names)


# ─────────────────────────────────────────────
# 4. Fine-tuning complet
# ─────────────────────────────────────────────
def run_finetune(args):
    from transformers import (
        AutoTokenizer,
        AutoModelForSeq2SeqLM,
        Seq2SeqTrainer,
        Seq2SeqTrainingArguments,
        DataCollatorForSeq2Seq,
    )

    # override defaults with arguments
    output_dir = Path(args.output_dir) if args.output_dir else OUTPUT_DIR
    num_epochs = args.num_train_epochs or 5
    batch_size = args.per_device_train_batch_size or 8
    learning_rate = args.learning_rate or 3e-4

    logger.info(f"Chargement du modèle de base : {BASE_MODEL}")
    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL)
    model     = AutoModelForSeq2SeqLM.from_pretrained(BASE_MODEL)

    # Chargement et split train/eval
    ds       = load_jsonl_dataset()
    split    = ds.train_test_split(test_size=0.1, seed=42)
    train_ds = tokenize_dataset(split["train"],  tokenizer)
    eval_ds  = tokenize_dataset(split["test"],   tokenizer)

    logger.info(f"Train : {len(train_ds)} exemples | Eval : {len(eval_ds)} exemples")

    # Arguments d'entraînement
    training_args = Seq2SeqTrainingArguments(
        output_dir=str(output_dir),
        num_train_epochs=num_epochs,
        per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=batch_size,
        learning_rate=learning_rate,
        weight_decay=0.01,
        logging_dir=str(output_dir / "logs"),
        logging_steps=10,
        save_total_limit=2,
        fp16=False,     # Passez à True si vous avez un GPU compatible
        report_to="none"
    )

    data_collator = DataCollatorForSeq2Seq(tokenizer, model=model, padding=True)

    trainer = Seq2SeqTrainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=eval_ds,
        tokenizer=tokenizer,
        data_collator=data_collator,
        # pas de callbacks pour compatibilité version
    )

    logger.info("Démarrage du fine-tuning...")
    trainer.train()

    # Sauvegarde du modèle fine-tuné
    output_dir.mkdir(parents=True, exist_ok=True)
    trainer.save_model(str(output_dir))
    tokenizer.save_pretrained(str(output_dir))
    logger.info(f"Modèle sauvegardé dans : {output_dir}")
    # update .env if exists
    update_env_var("HUGGINGFACE_MODEL", str(output_dir))
    logger.info(f".env mise à jour (ou générée) : HUGGINGFACE_MODEL={output_dir}")


# ─────────────────────────────────────────────
# 5. Mode RAG (index FAISS sur les feedbacks)
# ─────────────────────────────────────────────
def run_rag_index():
    """
    Construit un index FAISS à partir du dataset CSV pour la récupération
    de contexte similaire avant génération (RAG simple).
    Nécessite : pip install faiss-cpu sentence-transformers
    """
    try:
        import faiss
        import numpy as np
        from sentence_transformers import SentenceTransformer
    except ImportError:
        logger.error("Installez les dépendances : pip install faiss-cpu sentence-transformers")
        return

    df = load_csv()

    # Colonne de texte à indexer (adaptez selon votre CSV)
    text_col = "feedback" if "feedback" in df.columns else df.columns[0]
    texts    = df[text_col].fillna("").tolist()

    logger.info(f"Encodage de {len(texts)} feedbacks avec sentence-transformers...")
    encoder    = SentenceTransformer("all-mpnet-base-v2")  # ← CORRECT pour l'embedding
    embeddings = encoder.encode(texts, show_progress_bar=True, convert_to_numpy=True)

    # Construction de l'index FAISS
    dimension = embeddings.shape[1]
    index     = faiss.IndexFlatL2(dimension)
    index.add(embeddings.astype("float32"))

    index_path = BASE_DIR / "rag_index.faiss"
    faiss.write_index(index, str(index_path))
    df.to_csv(BASE_DIR / "rag_corpus.csv", index=False)

    logger.info(f"Index FAISS sauvegardé : {index_path} ({index.ntotal} vecteurs)")
    logger.info("Utilisez ce fichier dans llm_service.py pour enrichir vos prompts avec du contexte similaire.")


# ─────────────────────────────────────────────
# 6. Évaluation rapide du modèle
# ─────────────────────────────────────────────
def run_evaluate():
    """Test rapide du modèle sur quelques exemples du dataset."""
    from transformers import AutoTokenizer, AutoModelForSeq2SeqLM

    # use fine-tuned model if directory contains files, otherwise fall back to base
    if OUTPUT_DIR.exists() and any(OUTPUT_DIR.iterdir()):
        model_path = str(OUTPUT_DIR)
    else:
        model_path = BASE_MODEL
    logger.info(f"Évaluation du modèle : {model_path}")

    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model     = AutoModelForSeq2SeqLM.from_pretrained(model_path)

    ds = load_jsonl_dataset()
    samples = ds.select(range(min(5, len(ds))))

    for i, ex in enumerate(samples):
        prompted = build_prompt(ex)
        inputs   = tokenizer(prompted["input_text"], return_tensors="pt", truncation=True, max_length=512)
        outputs  = model.generate(**inputs, max_new_tokens=256, num_beams=4)
        pred     = tokenizer.decode(outputs[0], skip_special_tokens=True)
        logger.info(f"\n--- Exemple {i+1} ---")
        logger.info(f"INPUT  : {prompted['input_text'][:100]}...")
        logger.info(f"CIBLE  : {prompted['target_text'][:150]}")
        logger.info(f"PRED   : {pred[:150]}")


# ─────────────────────────────────────────────
# Utilitaires
# ─────────────────────────────────────────────

def update_env_var(key: str, value: str, env_file: Path = BASE_DIR / ".env"):
    """Modifie ou ajoute une variable dans le fichier .env local."""
    try:
        if env_file.exists():
            lines = env_file.read_text().splitlines()
            found = False
            for i, line in enumerate(lines):
                if line.startswith(f"{key}="):
                    lines[i] = f"{key}={value}"
                    found = True
                    break
            if not found:
                lines.append(f"{key}={value}")
            env_file.write_text("\n".join(lines) + "\n")
        else:
            env_file.write_text(f"{key}={value}\n")
    except Exception as e:
        logger.warning(f"Impossible de mettre à jour {env_file}: {e}")


# ─────────────────────────────────────────────
# Point d'entrée
# ─────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Fine-tuning / RAG pour le modèle qualité cacao")
    parser.add_argument(
        "--mode",
        choices=["finetune", "raggenerate", "evaluate"],
        default="finetune",
        help="finetune: entraîne le modèle | raggenerate: construit l'index FAISS | evaluate: teste le modèle"
    )
    # options pour le fine-tuning
    parser.add_argument("--output_dir", "-o", type=str, help="répertoire de sortie du modèle finetuné")
    parser.add_argument("--num_train_epochs", type=int, help="nombre d'époques")
    parser.add_argument("--per_device_train_batch_size", type=int, help="taille du batch")
    parser.add_argument("--learning_rate", type=float, help="taux d'apprentissage")
    args = parser.parse_args()

    if args.mode == "finetune":
        run_finetune(args)
    elif args.mode == "raggenerate":
        run_rag_index()
    elif args.mode == "evaluate":
        run_evaluate()


if __name__ == "__main__":
    main()