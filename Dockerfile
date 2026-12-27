FROM python:3.10-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends iproute2 iputils-ping util-linux \
 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
    --extra-index-url https://pypi.org/simple torch==2.7.1+cpu
RUN pip install --no-cache-dir pyzmq
WORKDIR /app
COPY main.py ./
COPY ddlsim ./ddlsim
ENV PYTHONPATH=/app
CMD ["python", "-m", "ddlsim", "scenarios"]
