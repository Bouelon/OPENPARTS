"""Point d'entrée du worker : ``dramatiq openparts_worker.main``.

Le broker doit être configuré avant l'import des acteurs.
"""

from openparts_worker.broker import configure_broker

broker = configure_broker()

from openparts_worker import actors  # noqa: E402, F401
