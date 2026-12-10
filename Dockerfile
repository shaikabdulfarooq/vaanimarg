
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    INDIA_PLACES_DB_PATH=/data/india_master/india_places.db

WORKDIR /code

COPY backend/requirements.txt /code/backend/requirements.txt

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /code/backend/requirements.txt

COPY backend/app /code/app

COPY backend/download_database.py /code/download_database.py

COPY backend/start.sh /code/start.sh

COPY data /data

RUN chmod +x /code/start.sh

EXPOSE 8000

CMD ["/code/start.sh"]
