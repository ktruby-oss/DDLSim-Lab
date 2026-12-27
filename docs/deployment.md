# Deployment

## Kubernetes (Helm)

The chart in `deploy/kubernetes/ddlsim` runs one DDP rank per pod as an Indexed Job.
netem is applied by an init container inside each pod's own network namespace.
The nodes need the `sch_netem` module and must allow `NET_ADMIN`.

```bash
docker build -t ddlsim-lab:1.0.0 .
kind load docker-image ddlsim-lab:1.0.0          # or push to your registry
helm install exp1 deploy/kubernetes/ddlsim --set netem="delay 20ms" --set nodes=2
kubectl wait --for=condition=complete job/exp1 --timeout=600s
kubectl logs -l job-name=exp1 -c rank
helm uninstall exp1
```

CI runs this chart on a single-node `kind` cluster. Runs across several physical
Kubernetes nodes (`spreadAcrossNodes=true`) are planned for the next release.

## Grafana and Prometheus

`python -m ddlsim export` serves `/metrics`: interface counters of the host or
container it runs in, and median, P95 and P99 of every saved run.

```bash
docker compose -f deploy/grafana/docker-compose.yml up -d --build
```

Open http://127.0.0.1:3000 and the "DDLSim-Lab overview" dashboard. The rate panels
show the exporter's own network namespace; run the exporter directly on a test
machine (`--host` set to a private address) to watch that machine's interfaces.

## Bare metal

```bash
bash deploy/bare-metal/setup.sh --check     # on each machine
sudo bash deploy/bare-metal/setup.sh
cp deploy/bare-metal/hosts.example.json hosts.json   # edit addresses and interfaces
python deploy/bare-metal/launch.py hosts.json --dry-run
python deploy/bare-metal/launch.py hosts.json
```

Key-based SSH must already work to every host. Measurements on physical multi-machine
hardware are planned for the next release.
