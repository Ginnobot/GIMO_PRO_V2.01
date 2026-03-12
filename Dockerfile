# 能源数据分析平台 Dockerfile
FROM python:3.10-slim

LABEL maintainer="Energy Platform Team"
LABEL description="能源数据分析平台 - 基于模块化架构的能源管理解决方案"

WORKDIR /app

# 使用国内 apt 源加速（阿里云，支持 sources.list 与 debian.sources）
RUN for f in /etc/apt/sources.list /etc/apt/sources.list.d/debian.sources; do \
      [ -f "$f" ] && sed -i 's|deb.debian.org|mirrors.aliyun.com|g; s|security.debian.org|mirrors.aliyun.com|g' "$f"; \
    done

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# 使用国内镜像加速 pip 安装（避免下载超时/无进度）
RUN pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple \
    && pip config set global.trusted-host pypi.tuna.tsinghua.edu.cn

RUN pip install --no-cache-dir --default-timeout=300 -r requirements.txt

COPY . .

RUN mkdir -p /app/logs /app/data /app/models /app/reports

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV APP_ENV=production

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
