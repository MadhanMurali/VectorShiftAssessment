# backend [start]
FROM debian:bookworm-slim AS backend

RUN groupadd --gid 1000 appuser && useradd --uid 1000 --gid appuser --shell /bin/bash --create-home appuser

ENV DEBIAN_FRONTEND=noninteractive
ENV REDIS_HOST=redis

# DEPS [start]
RUN apt-get -y update && \
    apt-get -y upgrade && \
    apt-get -y install \
        ca-certificates \
        curl \
        gnupg \
        libcurl4-openssl-dev \
        libssl-dev \
        python3 \
        python3-pip \
        python3-venv && \
        update-ca-certificates
# DEPS [end]

# PYTHON DEPS [start]
RUN python3 -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY ./backend/requirements.txt /home/appuser/requirements.txt
RUN pip install -r /home/appuser/requirements.txt
# PYTHON DEPS [end]

# cleanup
RUN apt-get autoremove -y && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

USER appuser
WORKDIR /home/appuser/backend

CMD ["uvicorn", "main:app", "--reload", "--host", "::", "--port", "8000"]
# backend [end]

# frontend [start]
FROM node:24-slim AS frontend

USER node
WORKDIR /home/node
ENV PATH=/home/node/.npm-global/bin:${PATH}
RUN mkdir -p ~/.npm-global/lib && npm config set prefix ~/.npm-global

WORKDIR /home/node/frontend

COPY --chown=node:node ./frontend/package.json /home/node/frontend/package.json
COPY --chown=node:node ./frontend/package-lock.json /home/node/frontend/package-lock.json

RUN npm i

ENV PORT=3000
ENV HOST=::

CMD ["npm", "start"]
# frontend [end]
