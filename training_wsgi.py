"""Entrypoint separato: gunicorn training_wsgi:app (solo servizio pilota dedicato)."""
from app.training_gateway import TrainingGateway
app = TrainingGateway.from_env()
