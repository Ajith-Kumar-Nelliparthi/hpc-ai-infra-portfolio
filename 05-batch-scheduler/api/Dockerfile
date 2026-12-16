FROM python:3.9-slim

WORKDIR /code

# Install system dependencies AND slurm-client
RUN apt-get update && apt-get install -y \
    curl \
    slurm-client \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the entire 'app' folder into /code/app
COPY app/ ./app/

EXPOSE 8000

# Tell Uvicorn to look for 'app' inside the 'app' module
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]