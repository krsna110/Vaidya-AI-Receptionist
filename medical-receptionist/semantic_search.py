"""Multilingual sentence embeddings from a pinned ONNX model. No patient text leaves the host."""

import os
from pathlib import Path
from functools import lru_cache
import numpy as np
import hashlib
import json
from sqlalchemy import text

ROOT = Path(
    os.getenv("EMBEDDING_MODEL_DIR", str(Path(__file__).with_name(".model-cache")))
)
REV = "2c4055b12046f11709e9df2c122e59ffbdc2f900"
URL = (
    f"https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/{REV}"
)


@lru_cache(maxsize=1)
def runtime():
    if not (ROOT / "model.onnx").is_file() or not (ROOT / "tokenizer.json").is_file():
        return None
    import onnxruntime as ort
    from tokenizers import Tokenizer

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(
        str(ROOT / "model.onnx"),
        sess_options=options,
        providers=["CPUExecutionProvider"],
    )
    tokenizer = Tokenizer.from_file(str(ROOT / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=128)
    return session, tokenizer


@lru_cache(maxsize=512)
def embedding(text):
    session, tokenizer = runtime()
    encoded = tokenizer.encode(text)
    ids = np.array([encoded.ids], dtype=np.int64)
    tensors = {
        "input_ids": ids,
        "attention_mask": np.ones_like(ids),
        "token_type_ids": np.zeros_like(ids),
    }
    values = session.run(None, {i.name: tensors[i.name] for i in session.get_inputs()})[
        0
    ]
    pooled = values[0].mean(axis=0) if values.ndim == 3 else values[0]
    return pooled / max(np.linalg.norm(pooled), 1e-8)


def similarity_scores(db, query, passages):
    query_vector = embedding(query)
    if db.bind.dialect.name != "postgresql":
        return [float(query_vector @ embedding(p)) for p in passages]
    # Persistent content-addressed vectors, scoped to this clinic database.
    keys = [hashlib.sha256((REV + p).encode()).hexdigest() for p in passages]
    existing = set(
        db.scalars(
            text("SELECT digest FROM clinic_vectors WHERE digest=ANY(:keys)"),
            {"keys": keys},
        )
    )
    for key, passage in zip(keys, passages):
        if key not in existing:
            db.execute(
                text(
                    "INSERT INTO clinic_vectors (digest,embedding) VALUES (:key,CAST(:vec AS vector)) ON CONFLICT DO NOTHING"
                ),
                {"key": key, "vec": json.dumps(embedding(passage).tolist())},
            )
    scores = dict(
        db.execute(
            text(
                "SELECT digest,1-(embedding <=> CAST(:query AS vector)) FROM clinic_vectors WHERE digest=ANY(:keys)"
            ),
            {"keys": keys, "query": json.dumps(query_vector.tolist())},
        ).all()
    )
    db.commit()
    return [scores[key] for key in keys]


if __name__ == "__main__":
    import requests

    ROOT.mkdir(exist_ok=True, parents=True)
    for remote, name in [
        ("tokenizer.json", "tokenizer.json"),
        ("onnx/model_quantized.onnx", "model.onnx"),
    ]:
        target = ROOT / name
        if target.exists():
            continue
        temp = target.with_suffix(".part")
        with requests.get(
            URL + "/" + remote, stream=True, timeout=(15, 120)
        ) as response:
            response.raise_for_status()
            with temp.open("wb") as fp:
                for chunk in response.iter_content(1024 * 1024):
                    fp.write(chunk)
        temp.replace(target)
    vector = embedding("What are the clinic hours?")
    print(f"Verified multilingual encoder with {len(vector)} dimensions")
