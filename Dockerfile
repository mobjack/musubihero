FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MUSUBI_ROOT=/app \
    NLTK_DATA=/usr/local/share/nltk_data \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN useradd --create-home --uid 1000 --shell /bin/bash musubi \
    && mkdir -p /app/data /app/tokens /app/logs /app/config \
    && chown -R musubi:musubi /app

COPY pyproject.toml README.md /app/
COPY src /app/src
RUN pip install --no-cache-dir /app \
    && python -c "import nltk; nltk.download('stopwords', download_dir='/usr/local/share/nltk_data')"

COPY --chown=musubi:musubi config/ignore_words.json /app/config/ignore_words.json
COPY --chown=musubi:musubi config/trained_db.json /app/config/trained_db.json
COPY --chown=musubi:musubi docker-entrypoint.sh /app/docker-entrypoint.sh
RUN chmod +x /app/docker-entrypoint.sh

USER musubi
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["monitor"]
