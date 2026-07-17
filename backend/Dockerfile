FROM python:3.11-slim

ARG MEMOLENS_INSTALL_TARGET=.
ARG PIP_INDEX_URL=https://pypi.org/simple
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml README.md ./
COPY app ./app
RUN python -m pip install --no-cache-dir --upgrade "pip>=26.1.2,<27"
RUN pip install --no-cache-dir --index-url "${PIP_INDEX_URL}" "${MEMOLENS_INSTALL_TARGET}"

RUN useradd --create-home --uid 10001 memolens && mkdir -p /data && chown memolens:memolens /data
USER memolens

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
