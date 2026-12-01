# Image du bac à sable de similarité : vecteur d'une vignette avec DINOv2-small
# (poids officiels de Meta, licence Apache-2.0) converti en ONNX.
# Étape 1 (réseau) : conversion avec torch ; étape 2 : image d'exécution, sans torch.
ARG PYTHON_IMAGE=python:3.13-slim

FROM ${PYTHON_IMAGE} AS export
# Révision figée du dépôt facebook/dinov2-small sur Hugging Face.
ARG DINOV2_REVISION=ed25f3a31f01632728cabb09d1542f84ab7b0056
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.15.0 \
    && pip install --no-cache-dir transformers==5.24.1 onnx==1.23.2
COPY export.py /tmp/export.py
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export REQUESTS_CA_BUNDLE=/run/secrets/extra_ca; fi; \
    mkdir /model && python /tmp/export.py "${DINOV2_REVISION}" /model/embed.onnx

FROM ${PYTHON_IMAGE}
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    pip install --no-cache-dir onnxruntime==1.32.0 numpy==2.5.5 pillow==13.0.0
COPY --from=export /model/embed.onnx /opt/openparts/embed.onnx
COPY --chmod=0755 openparts-embed /usr/local/bin/openparts-embed
USER 10001:10001
WORKDIR /tmp
CMD ["openparts-embed", "--help"]
