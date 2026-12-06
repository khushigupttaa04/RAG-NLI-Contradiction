FROM python:3.12-slim
WORKDIR /app
COPY api/requirements.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt
COPY api/ .
COPY rag/ ./rag/
COPY shared/ ./shared/
COPY nli/ ./nli/
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]