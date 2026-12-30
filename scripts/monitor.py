from deploy import *
from hashlib import sha256
from base64 import b64encode


def dashboards():
    groups = [
        (
            "Cluster health",
            [
                ("Ready by node", "mtb_node_ready"),
                ("Node CPU · mCPU", "mtb_node_cpu"),
                ("Node memory · MiB", "mtb_node_memory"),
                ("Backend ready", "mtb_pod_ready"),
            ],
        ),
        (
            "API performance",
            [
                (
                    "Requests per second by version",
                    "sum by(version)(rate(mtb_seconds_count[1m]))",
                ),
                (
                    "P95 seconds",
                    "histogram_quantile(.95,sum by(le)(rate(mtb_seconds_bucket[1m])))",
                ),
                (
                    "HTTP errors per second",
                    'sum by(class)(rate(mtb_seconds_count{class=~"4|5"}[1m]))',
                ),
                (
                    "Requests per pod IP per second",
                    "sum by(instance)(rate(mtb_seconds_count[1m]))",
                ),
            ],
        ),
        (
            "Horizontal scaling",
            [
                (
                    "Current and desired replicas",
                    '{__name__=~"mtb_current|mtb_desired|mtb_recommendation"}',
                ),
                ("CPU percent and target", '{__name__=~"mtb_utilization|mtb_target"}'),
                ("CPU · mCPU", "mtb_pod_cpu"),
                ("Memory · MiB", "mtb_pod_memory"),
            ],
        ),
        (
            "Workspace operations",
            [
                (
                    "Provisioning mean seconds",
                    'sum(rate(mtb_seconds_sum{route="/api/register"}[5m]))/sum(rate(mtb_seconds_count{route="/api/register"}[5m]))',
                ),
                (
                    "Import mean seconds",
                    'sum(rate(mtb_seconds_sum{route="/api/imports",method="POST"}[5m]))/sum(rate(mtb_seconds_count{route="/api/imports",method="POST"}[5m]))',
                ),
                (
                    "Meeting operations per second",
                    'sum by(method)(rate(mtb_seconds_count{route=~"/api/meetings.*"}[1m]))',
                ),
                (
                    "File operations per second",
                    'sum by(method)(rate(mtb_seconds_count{route=~"/api/files.*"}[1m]))',
                ),
            ],
        ),
    ]
    result = {}
    for i, (title, queries) in enumerate(groups, 1):
        panels = [
            dict(
                id=j + 1,
                title=label,
                type="timeseries",
                gridPos=dict(w=12, h=9, x=j % 2 * 12, y=j // 2 * 9),
                datasource=dict(type="prometheus", uid="mtb"),
                targets=[dict(expr=q, refId="A")],
            )
            for j, (label, q) in enumerate(queries)
        ]
        result[str(i) + ".json"] = json.dumps(
            dict(
                uid="mtb-" + str(i),
                title=title,
                schemaVersion=39,
                refresh="5s",
                time={"from": "now-15m", "to": "now"},
                panels=panels,
            )
        )
    return result


def component(name, image, port, paths={}, env={}, args=[], ready="/state", memory=128):
    vols = []
    mounts = []
    for i, (path, files) in enumerate(paths.items()):
        ident = name + "-" + str(i)
        apply(
            dict(
                apiVersion="v1", kind="ConfigMap", metadata=dict(name=ident), data=files
            ),
            MON,
        )
        vols.append(dict(name=ident, configMap=dict(name=ident)))
        mounts.append(dict(name=ident, mountPath=path, readOnly=True))
    label = {"app": name}
    c = dict(
        name=name,
        image=image,
        imagePullPolicy="Never",
        args=args,
        ports=[dict(containerPort=port)],
        volumeMounts=mounts,
        env=[dict(name=k, value=v) for k, v in env.items()],
        resources=dict(
            requests=dict(cpu="25m", memory="48Mi"),
            limits=dict(cpu="500m", memory=str(memory) + "Mi"),
        ),
        readinessProbe=dict(
            httpGet=dict(path=ready, port=port), periodSeconds=5, timeoutSeconds=3
        ),
    )
    if name == "grafana":
        apply(
            dict(
                apiVersion="v1",
                kind="Secret",
                metadata=dict(name="grafana"),
                stringData={"GF_SECURITY_ADMIN_PASSWORD": secret()["grafana"]},
            ),
            MON,
        )
        c["envFrom"] = [dict(secretRef=dict(name="grafana"))]
    spec = dict(
        automountServiceAccountToken=name == "observer",
        serviceAccountName="observer" if name == "observer" else "default",
        containers=[c],
        volumes=vols,
    )
    meta = dict(
        labels=label,
        annotations={"mtb/config": sha256(json.dumps(paths).encode()).hexdigest()},
    )
    apply(
        dict(
            apiVersion="apps/v1",
            kind="Deployment",
            metadata=dict(name=name),
            spec=dict(
                selector=dict(matchLabels=label),
                template=dict(metadata=meta, spec=spec),
            ),
        ),
        MON,
    )
    apply(
        dict(
            apiVersion="v1",
            kind="Service",
            metadata=dict(name=name),
            spec=dict(selector=label, ports=[dict(port=port)]),
        ),
        MON,
    )


def graf(path):
    token = b64encode(("admin:" + secret()["grafana"]).encode()).decode()
    req = http.Request(
        URL + "/grafana/api/" + path, headers={"Authorization": "Basic " + token}
    )
    return json.load(http.urlopen(req, timeout=6))


def monitor():
    verify()
    light = os.getenv("LIGHT", "0")
    run(
        "kubectl",
        "--kubeconfig",
        str(LAB / "config"),
        "--context",
        CTX,
        "apply",
        "-f",
        OBS + "access.yaml",
        show=True,
    )
    component("observer", "mtb-lab/observer:v1", 8080, env={"LIGHT": light})
    if light == "1":
        k("delete", "deploy,svc", "prometheus", "grafana", "--ignore-not-found", ns=MON)
        k("delete", "ingress", "grafana", "--ignore-not-found", ns=MON)
        return
    load(PROM, GRAF)

    def file(name):
        return Path(OBS + name + ".yaml").read_text()

    component(
        "prometheus",
        PROM,
        9090,
        {"/etc/prometheus": {"prometheus.yml": file("prometheus")}},
        args=[
            "--config.file=/etc/prometheus/prometheus.yml",
            "--storage.tsdb.retention.time=4h",
            "--storage.tsdb.path=/prometheus",
        ],
        ready="/-/ready",
        memory=400,
    )
    component(
        "grafana",
        GRAF,
        3000,
        {
            "/etc/grafana/provisioning/datasources": {"lab.yaml": file("datasource")},
            "/etc/grafana/provisioning/dashboards": {"lab.yaml": file("provider")},
            "/var/lib/grafana/dashboards": dashboards(),
        },
        env={
            "GF_SERVER_ROOT_URL": URL + "/grafana/",
            "GF_SERVER_SERVE_FROM_SUB_PATH": "true",
            "GF_ANALYTICS_REPORTING_ENABLED": "false",
            "GF_ANALYTICS_CHECK_FOR_UPDATES": "false",
            "GF_PLUGINS_PREINSTALL_DISABLED": "true",
            "GF_USERS_ALLOW_SIGN_UP": "false",
        },
        ready="/grafana/api/health",
        memory=384,
    )
    k("apply", "-f", OBS + "grafana.yaml", ns=MON)
    for name in ["observer", "prometheus", "grafana"]:
        k("rollout", "status", "deploy/" + name, "--timeout=170s", ns=MON, show=True)
    retry(lambda: graf("health")["database"] == "ok")
    print(
        [
            graf("dashboards/uid/mtb-" + str(n))["dashboard"]["title"]
            for n in range(1, 5)
        ]
    )
    print(graf("datasources/uid/mtb/health"))


if __name__ == "__main__":
    monitor()
