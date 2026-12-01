FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV SQLITE_BUFFER_PATH=/data/buffer.db
CMD ["python", "main.py"]
