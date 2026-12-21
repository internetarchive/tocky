FROM python:3.14-slim-trixie

# Choose the OCR engines to install. Note installing these increases the image size
# drastically. The available options are "tesseract" and "easyocr", or both! E.g.
# ARG OCR_ENGINES="tesseract easyocr"
ARG OCR_ENGINES=""

# Config options to run in private environment
ARG PIP_INDEX_URL=""
ARG APT_MIRROR=""
ARG HTTPS_PROXY=""
ARG NO_PROXY=""

# Add the Tesseract OCR repository and install Tesseract OCR
RUN if [ -n "$APT_MIRROR" ]; then \
        echo "deb $APT_MIRROR/debian trixie main contrib non-free" > /etc/apt/sources.list && \
        echo "deb $APT_MIRROR/debian trixie-updates main contrib non-free" >> /etc/apt/sources.list && \
        echo "deb $APT_MIRROR/debian-security trixie-security main contrib non-free" >> /etc/apt/sources.list && \
        # Debian repositories with frequent updates e.g.,
        # ${distro}-security, ${distro}-updates, and ${distro}-backports
        # have a short (one week) Valid-Until expiry
        # which conflicts with our practice of a local apt-mirror updating weekly
        echo 'Acquire::Check-Valid-Until "false";' > /etc/apt/apt.conf.d/99no-check-valid-until && \
        apt update -o Dir::Etc::sourcelist="sources.list" -o Dir::Etc::sourceparts="-" -o APT::Get::List-Cleanup="0"; \
    else \
        apt-get update; \
    fi \
    && if echo $OCR_ENGINES | grep -q tesseract; then \
        apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng; \
    fi \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv==0.14.0

WORKDIR /tocky

# Install via an exported requirements file (pinned versions + hashes, no URLs) rather
# than `uv sync`: uv.lock embeds pypi.org file URLs, which would bypass PIP_INDEX_URL.
COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-dev --no-emit-project --extra app \
        $(for e in $OCR_ENGINES; do echo "--extra $e"; done) -o /tmp/requirements.txt \
    && UV_DEFAULT_INDEX="${PIP_INDEX_URL:-https://pypi.org/simple}" \
        uv pip install --system --no-cache --require-hashes --compile-bytecode -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt
COPY ./ /tocky

ENV PYTHONPATH=/tocky
WORKDIR /tocky

EXPOSE 5000

CMD ["uvicorn", "app.app:app", "--host", "0.0.0.0", "--port", "5000"]
