"""Gunicorn config (Phase 9 hardening).

Sync workers handle the CPU-light, IO-light command path; a pool of threads
(gthread) absorbs the IO-bound read path and LLM calls without blocking workers.
"""
import multiprocessing
import os

bind = "0.0.0.0:5000"
workers = int(os.getenv("GUNICORN_WORKERS", multiprocessing.cpu_count() * 2 + 1))
worker_class = os.getenv("GUNICORN_WORKER_CLASS", "gthread")
threads = int(os.getenv("GUNICORN_THREADS", "4"))
timeout = int(os.getenv("GUNICORN_TIMEOUT", "60"))
graceful_timeout = 30
keepalive = 5
max_requests = 1000
max_requests_jitter = 100
accesslog = "-"
errorlog = "-"
# structlog renders JSON; let gunicorn's own access log stay terse.
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(D)sus'
