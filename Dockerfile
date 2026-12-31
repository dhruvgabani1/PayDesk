FROM python:3.12-slim
WORKDIR /code
COPY requirements.txt integrations.txt ./
RUN pip install --no-cache-dir -r integrations.txt
COPY *.py *.html policies.json ./
USER 10001
CMD ["uvicorn","app:api","--host","0.0.0.0","--port","8000"]
