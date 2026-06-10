web: gunicorn wsgi:app -c docker/gunicorn.conf.py
release: flask --app wsgi:app db upgrade
projections: python -m ledgerline.interfaces.workers.projection_worker
saga: python -m ledgerline.interfaces.workers.saga_worker
