# Image du bac à sable de tranchage : PrusaSlicer 2.9.4 (Ubuntu 26.04 LTS).
FROM ubuntu:26.04

# Certificat d'autorité facultatif (proxy TLS d'entreprise), voir docs/architecture.md.
RUN --mount=type=secret,id=extra_ca,required=false,mode=0444 \
    if [ -s /run/secrets/extra_ca ]; then \
        sed -i 's|http://|https://|g' /etc/apt/sources.list.d/ubuntu.sources; \
        echo 'Acquire::https::CAInfo "/run/secrets/extra_ca";' > /etc/apt/apt.conf.d/99-extra-ca; \
    fi; \
    apt-get update \
    && apt-get install -y --no-install-recommends prusa-slicer=2.9.4+dfsg-4 \
    && rm -f /etc/apt/apt.conf.d/99-extra-ca \
    && rm -rf /var/lib/apt/lists/*

COPY printer.ini /etc/openparts/printer.ini
COPY --chmod=0755 openparts-slice /usr/local/bin/openparts-slice
USER 10001:10001
WORKDIR /tmp
CMD ["prusa-slicer", "--help"]
