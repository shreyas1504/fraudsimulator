# Hugging Face Space (Docker SDK). Copy this file to the Space repository's root as `Dockerfile`;
# see docs/deploy.md. Spaces route traffic to port 7860.
FROM python:3.12-slim
WORKDIR /home/user/app
COPY . .
RUN pip install --no-cache-dir -e ".[product,app]"
EXPOSE 7860
CMD ["streamlit", "run", "app/Home.py", "--server.port", "7860", "--server.address", "0.0.0.0", "--server.headless", "true"]
