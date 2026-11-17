# Feuille de route

## Phases du MVP

1. **Socle** : Docker Compose, modèles et migrations, manifeste. *Terminée.*
2. **Indexation et build** : `POST /pieces`, clonage, une version par tag,
   build OpenSCAD (STL, 3MF, vignette PNG) dans un conteneur jetable,
   validation trimesh puis PrusaSlicer, statut et journaux des jobs.
   *Terminée.*
3. **API de consultation** : liste paginée, fiche, versions, téléchargement
   par URL signée, recherche Meilisearch (texte et filtres).
4. **Frontend** : Angular avec rendu serveur, visionneuse three.js, mise en
   page mobile d'abord.
5. **Comptes et webhooks** : OAuth GitHub, reconstruction à chaque nouveau
   tag, relation de fork sur la fiche.

## Hors périmètre du MVP

Idées notées pour plus tard. Elles ne sont **pas** codées dans le MVP.

- **Forge git intégrée** : héberger les dépôts sur la plateforme au lieu de
  pointer vers GitHub, GitLab ou Codeberg.
- **Interactions sociales** : commentaires, likes, favoris, suivi d'auteurs.
- **Paiement** : pièces payantes, dons, rémunération des auteurs.
- **Autres moteurs CAO** : CadQuery et build123d. Ils exécutent du Python
  utilisateur et demandent un bac à sable plus strict qu'OpenSCAD.
- **Personnalisateur dans le navigateur** : modifier les paramètres et voir
  le résultat en direct, par exemple avec OpenSCAD compilé en WebAssembly.
- **Variantes paramétrées à la demande** : construire et mettre en cache des
  combinaisons de paramètres. Le modèle `Artifact` prévoit déjà l'empreinte
  des paramètres (`parameters_hash`).
- **Reconstruction à la demande** : relancer un build ou une validation sans
  réindexer (aujourd'hui : `POST /pieces` réindexe ; une version existante
  n'est pas reconstruite).
- **Dépôts GitLab en sous-groupes** (`gitlab.com/groupe/sous-groupe/dépôt`) :
  le MVP n'accepte que `/propriétaire/dépôt`.
- **Impression directe** : envoi vers une imprimante ou un service
  d'impression.
- **Profils d'imprimante** : estimations de temps et de filament par modèle
  d'imprimante et par matière (le MVP utilise un profil générique PLA).
