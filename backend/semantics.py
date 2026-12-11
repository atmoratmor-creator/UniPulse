import logging
import re
from collections import Counter
from functools import lru_cache
from threading import Lock

import numpy as np

from .prepare_model import MODEL_HOME


log = logging.getLogger(__name__)
load_lock = Lock()


@lru_cache(maxsize=1)
def model():
    if not all((MODEL_HOME / name).is_file() for name in ("tokenizer.json", "model.onnx")):
        return None
    try:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(MODEL_HOME / "tokenizer.json"))
        tokenizer.enable_truncation(max_length=128)
        tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(str(MODEL_HOME / "model.onnx"),
                                       sess_options=options, providers=["CPUExecutionProvider"])
        return tokenizer, session
    except Exception:
        log.exception("Could not load the UniPulse language model")
        return None


def availability():
    with load_lock:
        return "model" if model() else "lexical"


def dense_embeddings(texts, encoder):
    tokenizer, session = encoder
    output = []
    for start in range(0, len(texts), 16):
        tokens = tokenizer.encode_batch(texts[start:start + 16])
        arrays = {
            "input_ids": np.array([row.ids for row in tokens], dtype=np.int64),
            "attention_mask": np.array([row.attention_mask for row in tokens], dtype=np.int64),
            "token_type_ids": np.array([row.type_ids for row in tokens], dtype=np.int64),
        }
        vectors = session.run(None, {item.name: arrays[item.name] for item in session.get_inputs()})[0]
        mask = arrays["attention_mask"][:, :, None]
        output.append((vectors * mask).sum(axis=1) / mask.sum(axis=1))
    matrix = np.concatenate(output).astype(np.float32)
    matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-9)
    return matrix @ matrix.T


def lexical(texts):
    features = []
    for text in texts:
        words = re.findall(r"[а-яa-z]{3,}", text.lower().replace("ё", "е"))
        features.append(Counter(word[i:i + 3] for word in words for i in range(len(word) - 2)))
    lengths = [max(sum(value * value for value in row.values()) ** .5, 1) for row in features]
    matrix = np.eye(len(texts), dtype=np.float32)
    for i, row in enumerate(features):
        for j in range(i):
            dot = sum(count * features[j].get(key, 0) for key, count in row.items())
            matrix[i, j] = matrix[j, i] = dot / (lengths[i] * lengths[j])
    return matrix


def similarities(texts):
    if availability() == "model":
        try:
            return dense_embeddings(texts, model()), "model"
        except Exception:
            log.exception("Could not compute embeddings")
    return lexical(texts), "lexical"
