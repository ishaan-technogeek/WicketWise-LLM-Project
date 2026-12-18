# WicketWise backend image.
#
# BUILD FROM THE REPOSITORY ROOT - the build context is the repo root, not this
# directory:
#
#     docker build -f python_backend/Dockerfile -t wicketwise-api .
#
# The context has to be the root because the application is imported as the
# package `python_backend.main`, so the package directory must sit *inside* the
# working directory rather than be the working directory. The root
# .dockerignore is an allowlist that keeps the Next.js app, node_modules, the
# virtualenv and the tests out of the context, so the root context costs
# nothing. render.yaml sets `dockerContext: .` to match.
#
# Runtime: Python 3.12 (the local machine has only 3.14, which is untested
# across this stack), one uvicorn worker, non-root, read-only data.

FROM python:3.12-slim

# PORT is read by the CMD below. 10000 is Render's default; Cloud Run and Fly
# inject 8080 and override it, so the image needs no per-platform edit.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app \
    PORT=10000

WORKDIR /app

# Created before the dependency layer so the uid is stable across rebuilds.
RUN useradd --create-home --uid 1000 --shell /usr/sbin/nologin appuser

# Dependencies first, in their own layer: requirements.txt changes far less
# often than the source, so an edit to a handler does not re-resolve the wheels.
COPY python_backend/requirements.txt /app/python_backend/requirements.txt
RUN pip install --no-cache-dir -r python_backend/requirements.txt

# The source, the few-shot corpora and the 12 MB read-only SQLite snapshot.
# Deliberately NOT chowned to appuser: the tree stays root-owned and is
# read-only to the user the process runs as, which is most of the point of
# running non-root. Owning its own modules would let a code-execution or
# path-traversal bug rewrite them (picked up on the next restart) or corrupt the
# snapshot - mode=ro stops SQLite writing through the connection, not an
# arbitrary open(..., "wb"). Nothing in the runtime writes under /app:
# PYTHONDONTWRITEBYTECODE is set above and INDEX_CACHE_DIR defaults to /tmp.
COPY python_backend /app/python_backend

USER appuser

EXPOSE 10000

# No HEALTHCHECK: the platform probes /health over HTTP (healthCheckPath in
# render.yaml), and a container-local probe would only duplicate it while adding
# a curl or python process to a 512 MB box every 30 seconds.
#
# sh -c, then exec: the shell expands ${PORT} and is then replaced by uvicorn, so
# uvicorn is pid 1 and receives SIGTERM directly on a platform shutdown.
# --workers 1 is a memory decision, not a concurrency one: the handlers are
# synchronous and run in the threadpool, and settings.max_concurrent_pipelines
# caps how many analyses run at once.
# --proxy-headers makes uvicorn honour X-Forwarded-* from a trusted proxy; the
# default forwarded-allow-ips (127.0.0.1) stays, so a direct caller cannot spoof
# its client IP into the logs. Set FORWARDED_ALLOW_IPS if the platform's proxy
# needs to be trusted explicitly.
CMD ["sh", "-c", "exec uvicorn python_backend.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --proxy-headers"]
