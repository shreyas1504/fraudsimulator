FROM python:3.12-slim
WORKDIR /srv
COPY pyproject.toml README.md ./
COPY contracts contracts
COPY fraudlab fraudlab
COPY agentguard agentguard
COPY configs configs
COPY api api
RUN pip install --no-cache-dir ".[lab,app]"
EXPOSE 8000
CMD ["uvicorn", "api.app:app", "--host", "0.0.0.0", "--port", "8000"]
