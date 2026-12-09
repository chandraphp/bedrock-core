FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY examples/sre_ai_bot/ ./examples/sre_ai_bot/
RUN python -m pip install --no-cache-dir .

CMD ["python", "-m", "examples.sre_ai_bot.loki_demo"]