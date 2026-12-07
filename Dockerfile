FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --create-home stokku && install -d -o stokku -g stokku /app/staticfiles /app/media
COPY --chown=stokku:stokku . .
USER stokku
EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
