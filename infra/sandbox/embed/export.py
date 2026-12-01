"""Convertit DINOv2-small (poids officiels de Meta, Apache-2.0) en ONNX.

Exécuté seulement à la construction de l'image du bac à sable, avec réseau ;
l'image finale ne contient ni torch ni transformers.

Sortie du modèle : vecteur de 768 nombres, normalisé (norme 1), formé du jeton
de classe et de la moyenne des jetons de zone de l'image.
"""

import sys

import torch
from transformers import AutoModel

REVISION = sys.argv[1]
OUTPUT = sys.argv[2]


class Embedder(torch.nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.model = AutoModel.from_pretrained("facebook/dinov2-small", revision=REVISION)

    def forward(self, pixels: torch.Tensor) -> torch.Tensor:
        hidden = self.model(pixel_values=pixels).last_hidden_state
        vector = torch.cat([hidden[:, 0], hidden[:, 1:].mean(1)], 1)
        return torch.nn.functional.normalize(vector, dim=1)


model = Embedder().eval()
with torch.no_grad():
    torch.onnx.export(
        model,
        (torch.zeros(1, 3, 224, 224),),
        OUTPUT,
        input_names=["pixels"],
        output_names=["vector"],
        opset_version=17,
        dynamo=False,
    )
