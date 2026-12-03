from celery import Celery

celery_app = Celery(
    "pdf_chat",
    broker="redis://redis:6379/0",
    backend="redis://redis:6379/1",
    include=["app/features/documents/tasks.py"]
)