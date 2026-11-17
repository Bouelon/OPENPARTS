# Serveur git de développement : sert les pièces de examples/ comme dépôts git
# (HTTP « smart », dulwich). Uniquement pour le développement et les tests de
# bout en bout, jamais en production.
FROM python:3.13-slim

RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    pip install --no-cache-dir "dulwich==1.2.21"

RUN useradd --system --uid 10001 --user-group --no-create-home git \
    && install -d -m 0755 /app
COPY --chmod=0644 serve.py /app/serve.py
USER git
ENV PYTHONUNBUFFERED=1
EXPOSE 8080
HEALTHCHECK --interval=5s --timeout=3s --retries=20 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=2)"]
CMD ["python", "/app/serve.py", "/examples", "--port", "8080"]
