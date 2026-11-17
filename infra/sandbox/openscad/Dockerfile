# Image du bac à sable de build : OpenSCAD (moteur Manifold, export 3MF, rendu sans écran).
# Instantané de développement figé par son empreinte : la version stable d'OpenSCAD
# n'a pas Manifold. Version : 2026.11.16, Manifold 3.5.4, lib3mf 1.8.1.
FROM openscad/openscad:trixie.2026-11-16@sha256:c7e532e701d3add64de98c317abbbcacbf1ab9efb656014dcb001b90e7538c38

COPY --chmod=0755 openparts-build /usr/local/bin/openparts-build
USER 10001:10001
WORKDIR /tmp
ENTRYPOINT []
CMD ["openscad", "--version"]
