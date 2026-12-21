FROM python:3.12-slim
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY harmonifl ./harmonifl
RUN python -m pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && python -m pip install --no-cache-dir . \
 && useradd -m runner && mkdir runs && chown runner runs
USER runner
ENTRYPOINT ["harmonifl"]
CMD ["federate"]
