FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . && mkdir -p /data
EXPOSE 8765
CMD ["silsila", "--db", "/data/silsila.db", "serve", "--host", "0.0.0.0", "--port", "8765"]
