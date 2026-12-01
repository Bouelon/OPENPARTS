"""Lecture du vecteur de similarité écrit par le bac à sable (données non fiables)."""

from __future__ import annotations

import json
import math

import pytest

from openparts_worker.similarity import EMBEDDING_DIM, EmbeddingError, parse_embedding
from worker.tests.jobfixtures import unit_embedding


def test_vecteur_valide() -> None:
    model, vector = parse_embedding(unit_embedding(3).decode())
    assert model == "modele-essai"
    assert len(vector) == EMBEDDING_DIM
    assert vector[3] == 1.0
    assert math.fsum(v * v for v in vector) == 1.0


def vecteur(**changes: object) -> str:
    data: dict[str, object] = {"model": "m", "vector": [1.0] + [0.0] * (EMBEDDING_DIM - 1)}
    data.update(changes)
    return json.dumps(data)


@pytest.mark.parametrize(
    "raw",
    [
        "pas du JSON",
        "[]",
        vecteur(model=""),
        vecteur(model="x" * 65),
        vecteur(model=3),
        vecteur(vector=[1.0]),
        vecteur(vector="1,0"),
        vecteur(vector=[True] + [0.0] * (EMBEDDING_DIM - 1)),
        vecteur(vector=["1"] + [0.0] * (EMBEDDING_DIM - 1)),
        vecteur(vector=[2.0] + [0.0] * (EMBEDDING_DIM - 1)),
        vecteur(vector=[0.0] * EMBEDDING_DIM),
        vecteur(vector=[1.0] + [0.0] * (EMBEDDING_DIM - 2) + [math.nan]),
        vecteur(vector=[1.0] + [0.0] * (EMBEDDING_DIM - 2) + [math.inf]),
    ],
)
def test_vecteurs_refuses(raw: str) -> None:
    with pytest.raises(EmbeddingError):
        parse_embedding(raw)
