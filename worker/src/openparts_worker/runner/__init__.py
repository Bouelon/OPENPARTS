"""Service ``runner`` : exécute les builds dans des conteneurs jetables.

C'est le seul composant qui parle à Docker, et uniquement via un proxy de
socket filtrant. Son API n'accepte que deux tâches (``openscad`` et
``slice``) : l'image, la commande, les montages et toutes les limites sont
fixés ici, jamais par l'appelant.
"""
