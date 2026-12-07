ARG PYTHON_IMAGE=docker.arvancloud.ir/python:3.14-slim
ARG UV_VERSION=0.13.9

# نسخهٔ uv هنگام build مشخص می‌شود
FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

# مرحلهٔ اول: نصب وابستگی‌های پایتون
FROM ${PYTHON_IMAGE} AS builder

WORKDIR /build

COPY debian.sources /etc/apt/sources.list.d

RUN apt update \
    && apt install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        libjpeg-dev \
        zlib1g-dev \
        libfreetype6-dev \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never

COPY pyproject.toml uv.lock ./

RUN uv sync \
    --python /usr/local/bin/python \
    --locked \
    --no-dev \
    --no-install-project

# مرحلهٔ دوم: ایمیج پایهٔ اجرا
FROM ${PYTHON_IMAGE} AS runtime

WORKDIR /home/app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libpq5 \
        libjpeg62-turbo \
        zlib1g \
        libfreetype6 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv

ENV VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
