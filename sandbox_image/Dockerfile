# Challenge Hub sandbox image. Student miner.py + ONNX run in here, nothing else.
# Build: sandbox_image/build.sh  (tag chub-sandbox:1). Needs internet once; the result is saved to a tar for the bundle.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Exact versions with hashes (requirements.lock is generated from requirements.in with `uv pip compile`).
# opencv-python-headless needs no libGL/libglib, so no apt packages are installed at all.
COPY requirements.lock /tmp/requirements.lock
RUN pip install --require-hashes --no-deps -r /tmp/requirements.lock \
 && pip uninstall -y pip setuptools wheel \
 && rm -rf /tmp/* /root/.cache \
 && find / -xdev -perm /6000 -type f -exec chmod a-s {} + 2>/dev/null || true

COPY harness.py /opt/chub/harness.py
RUN chmod 0755 /opt/chub && chmod 0644 /opt/chub/harness.py

USER 65534:65534
WORKDIR /tmp
ENV HOME=/tmp
# -I: ignore PYTHON* env vars, user site and the cwd, so nothing in /tmp or /submission shadows the harness imports.
ENTRYPOINT ["python", "-I", "/opt/chub/harness.py"]
