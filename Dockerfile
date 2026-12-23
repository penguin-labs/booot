FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends fonts-dejavu-core tzdata && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY cards/ cards/
COPY filters/ filters/
COPY puzzles/ puzzles/
RUN python -c "import main, library; assert len(library.STYLES) == 72 and len(library.PUZZLES) == 32"
CMD ["python","main.py"]
