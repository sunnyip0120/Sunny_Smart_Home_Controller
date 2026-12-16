FROM python:3.13-slim-trixie

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

# The Pi already resolves sunny-ir.local through Avahi. Use its socket
# from the container so the ESP32 certificate hostname keeps working.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libnss-mdns \
    && sed -i 's/^hosts:.*/hosts: files mdns4_minimal [NOTFOUND=return] dns/' /etc/nsswitch.conf \
    && rm -rf /var/lib/apt/lists/*

COPY gateway/requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY gateway/app.py gateway/storage.py gateway/tokens.py ./gateway/
COPY lan/controller.py ./lan/

EXPOSE 8091
CMD ["python", "-m", "gunicorn", "--bind", "127.0.0.1:8091", "--workers", "1", "--threads", "4", "--timeout", "25", "--graceful-timeout", "15", "gateway.app:create_app()"]
