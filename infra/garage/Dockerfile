# Garage (stockage objet compatible S3) avec un shell, pour le script d'initialisation.
# L'image officielle ne contient que le binaire.
ARG GARAGE_VERSION=v2.5.0
FROM dxflrs/garage:${GARAGE_VERSION} AS garage

FROM alpine:3.22
COPY --from=garage /garage /usr/local/bin/garage
COPY garage.toml /etc/garage.toml
COPY init.sh /usr/local/bin/garage-init
RUN chmod 0755 /usr/local/bin/garage-init
CMD ["garage", "server"]
