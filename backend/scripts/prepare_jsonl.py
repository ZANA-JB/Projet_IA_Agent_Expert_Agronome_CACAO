"""Convert the CSV dataset into a JSONL file suited for HuggingFace fine-tuning.
Each line will be an object with 'input' using the raw feedback text and 'output' containing a
concatenation or JSON of the labeled fields.
"""
import pandas as pd
import os
import json

DATA_PATH = os.path.join(os.path.dirname(__file__), '..', 'sac_nlp_dataset_qualite_cacao.csv')
OUTPUT_PATH = os.path.join(os.path.dirname(__file__), '..', 'sac_labels.jsonl')


def create_jsonl():
    df = pd.read_csv(DATA_PATH)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as fout:
        for _, row in df.iterrows():
            inp = row.get('feedback_brut', '')
            out_dict = {
                'categorie_probleme': row.get('categorie_probleme'),
                'severite': row.get('severite'),
                'points_critiques_extraits': row.get('points_critiques_extraits'),
                'recommandations': row.get('recommandations'),
            }
            # drop nan values
            out_dict = {k: v for k, v in out_dict.items() if pd.notna(v)}
            fout.write(json.dumps({'input': inp, 'output': json.dumps(out_dict, ensure_ascii=False)}) + '\n')
    print(f"JSONL généré dans {OUTPUT_PATH}")


if __name__ == '__main__':
    create_jsonl()
