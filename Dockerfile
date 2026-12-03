# Multi-arch image: linux/amd64, linux/arm64, linux/arm/v7.
# The builder stage is kept on purpose: uvicorn[standard] pulls httptools / uvloop / watchfiles
# and pydantic-core (all compiled), and not every one of them publishes a wheel for armv7l
# (uvloop in particular). The builder has a compiler so pip can fall back to a source build;
# the final stage only receives the installed packages. Drop this stage only if the full
# dependency set is verified wheel-only on all three platforms.
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential libyaml-dev libffi-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/requirements.txt
RUN pip install --prefix=/install -r /tmp/requirements.txt

# Full license texts of what was just installed for this architecture (uvloop included) and of CPython (#67),
# by sme-sim-common's generator. sme_sim_common is only installed under /install, so PYTHONPATH points at that
# site-packages; the generator needs nothing else (stdlib plus pip's vendored packaging). The --include /
# --fallback-dir paths are relative to /src, as in the exe build.
COPY LICENSE /src/LICENSE
COPY sme_modbus_sim/data/sunspec/LICENSE /src/sme_modbus_sim/data/sunspec/LICENSE
COPY scripts/licenses /src/scripts/licenses
WORKDIR /src
RUN PYTHONPATH="$(python -c 'import sysconfig; print(sysconfig.get_path("purelib", vars={"base": "/install"}))')" \
    python -m sme_sim_common.third_party_licenses -r /tmp/requirements.txt --prefix /install \
        --include "SME ModbusSim (MIT)=LICENSE" \
        --include "SunSpec model definitions (Apache-2.0)=sme_modbus_sim/data/sunspec/LICENSE" \
        --fallback-dir scripts/licenses --name "SME ModbusSim" \
        -o /licenses/THIRD-PARTY-LICENSES.txt


FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PYTHONPATH=/app

# libyaml for the PyYAML C extension when it was compiled in the builder stage;
# tzdata so `-e TZ=Asia/Tokyo` sets the clock used by the UI and time-based behaviors (default: UTC)
RUN apt-get update \
    && apt-get install -y --no-install-recommends libyaml-0-2 tzdata \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /install /usr/local

WORKDIR /app
COPY sme_modbus_sim ./sme_modbus_sim
COPY configs ./configs
# MIT license, third-party notices (incl. the python:3.12-slim / Debian base image) and full license texts
COPY LICENSE THIRD-PARTY-NOTICES ./
COPY --from=builder /licenses/THIRD-PARTY-LICENSES.txt ./
# `sme-modbus-sim ...` works in the image too (e.g. `sme-modbus-sim validate FILE`), from any working directory
RUN printf '#!/bin/sh\nexec python -m sme_modbus_sim "$@"\n' > /usr/local/bin/sme-modbus-sim \
    && chmod +x /usr/local/bin/sme-modbus-sim

# Run as an unprivileged user (so listen on ports >= 1024: 5020, not 502)
# Without -c the config is ~/.sme-modbus-sim/config.yaml (= /home/sim/.sme-modbus-sim/config.yaml), created from
# configs/demo-site.yaml on the first start; File > Save, user templates and named scenarios live there too.
# Mount a volume on that directory to keep them: -v sme-modbus-sim:/home/sim/.sme-modbus-sim
RUN useradd --create-home --uid 10001 sim && mkdir -p /home/sim/.sme-modbus-sim     && chown -R sim /app /home/sim/.sme-modbus-sim
USER sim

# Web UI, Modbus TCP, Modbus RTU over TCP (demo config)
EXPOSE 8081/tcp 5020/tcp 5021/tcp

# Liveness probe on the web port (GET /healthz needs no token even with SME_SIM_TOKEN set). It assumes the default
# --http-port 8081; when you change it, override with --health-cmd or --no-healthcheck.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3     CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8081/healthz', timeout=4)"]

CMD ["python", "-m", "sme_modbus_sim", "run", "--host", "0.0.0.0", "--http-port", "8081", "--no-browser"]
