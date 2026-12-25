# Single-service Railway demo: MySQL 8 and Relay share this container because
# the workspace's plan rejected a second Railway service.
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH

RUN printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d \
    && chmod +x /usr/sbin/policy-rc.d \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates mysql-server python3 python3-venv \
    && rm -rf /var/lib/apt/lists/* /var/lib/mysql/* /usr/sbin/policy-rc.d \
    && python3 -m venv /opt/venv

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir --timeout 180 --retries 10 -r requirements.txt

COPY app app
COPY db db
COPY deployment/railway/entrypoint.sh /usr/local/bin/relay-entrypoint
RUN chmod +x /usr/local/bin/relay-entrypoint

EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/relay-entrypoint"]
