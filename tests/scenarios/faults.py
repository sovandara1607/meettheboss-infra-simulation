from evidence import *


def routing():
    return {
        x["targetRef"]["name"]
        for s in resource("endpointslices", "-l", "kubernetes.io/service-name=backend")[
            "items"
        ]
        for x in s.get("endpoints", [])
        if x.get("conditions", {}).get("ready")
    }


def stream(e, a, m, end):
    with (e.dir / "requests.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(["seconds", "code", "ms", "instance", "version", "consistent"])
        while not end.is_set():
            t = time.monotonic()
            try:
                r = requests.get(
                    URL + "/api/meetings/" + m["id"],
                    headers={"Authorization": "Bearer " + a[0], "X-Workspace": a[1]},
                    timeout=2,
                    allow_redirects=False,
                )
                ok = r.status_code == 200 and r.json() == m
                row = [
                    r.status_code,
                    round((time.monotonic() - t) * 1000, 1),
                    r.headers.get("X-Instance"),
                    r.headers.get("X-Version"),
                    ok,
                ]
            except Exception:
                row = [0, round((time.monotonic() - t) * 1000, 1), "", "", False]
            w.writerow([round(t - e.start, 3), *row])
            f.flush()
            end.wait(0.18)


def fault(kind):
    name, procedure, expected = {
        "healing": (
            "06-healing",
            "Delete one owned backend pod and track a new ready UID by pod name.",
            "A different pod serves the shared record.",
        ),
        "worker": (
            "07-worker",
            "Stop one worker hosting a replica, wait for NotReady and endpoint removal, observe replacement, restart worker.",
            "The worker returns Ready and the meeting remains intact.",
        ),
        "rolling": (
            "08-rolling",
            "Roll backend from v1 to v2 and undo while polling one record.",
            "See v1, then v2, then v1 again.",
        ),
    }[kind]
    with Experiment(
        name,
        "Measure " + kind + " behavior",
        "Does a backend change interrupt data access?",
        procedure + " Poll at 180 ms intervals plus latency.",
        expected,
    ) as e:
        a = login()
        m = api("GET", "meetings", a).json()[0]
        retry(lambda: len(ready()) == 2, 70)
        before = snapshot()
        victim = next(
            p
            for p, v in before.items()
            if v["ready"] and v["node"].startswith(CTX + "-agent-")
        )
        node = before[victim]["node"]
        e.val.update(victim=victim, node=node)
        end = threading.Event()
        thread = threading.Thread(target=stream, args=(e, a, m, end))
        thread.start()

        def since():
            return round(time.monotonic() - t, 2)

        def replaced():
            return len(ready()) >= 2 and bool(set(ready()) - set(before))

        def nodeReady():
            return any(
                c["type"] == "Ready" and c["status"] == "True"
                for c in resource("node", node)["status"]["conditions"]
            )

        try:
            time.sleep(2)
            verify()
            t = time.monotonic()
            if kind == "healing":
                pod = resource("pod", victim)
                rs = resource("rs", pod["metadata"]["ownerReferences"][0]["name"])
                assert (
                    rs["metadata"]["ownerReferences"][0]["uid"]
                    == resource("deploy", "backend")["metadata"]["uid"]
                )
                k("delete", "pod", victim, "--wait=false")
                retry(lambda: set(snapshot()) - set(before), 60, 0.4)
                e.val["new_pod_seen_s"] = since()
                retry(replaced, 60, 0.6)
                e.val["ready_s"] = since()
            if kind == "worker":
                if node not in [CTX + "-agent-0", CTX + "-agent-1"] or not owned(
                    "container", node
                ):
                    raise RuntimeError("Invalid worker")
                try:
                    run("k3d", "node", "stop", node, show=True)
                    retry(lambda: not nodeReady(), 75, 1)
                    e.val["not_ready_s"] = since()
                    retry(lambda: victim not in routing(), 45, 1)
                    e.val["endpoint_removed_s"] = since()
                    e.val["endpoints"] = list(routing())
                    try:
                        retry(replaced, 45, 1)
                        e.val["rescheduled_s"] = since()
                    except RuntimeError:
                        e.val["rescheduled_s"] = None
                finally:
                    run("k3d", "node", "start", node, show=True)
                    retry(nodeReady, 75, 1)
                    e.val["worker_restored_s"] = since()
                    retry(lambda: len(ready()) >= 2, 90, 1)
                    e.val["nodes_after"] = k("get", "nodes")
            if kind == "rolling":
                assert all(x["image"].endswith(":v1") for x in before.values())
                k("set", "image", "deploy/backend", "backend=mtb-lab/backend:v2")
                try:
                    k("rollout", "status", "deploy/backend", "--timeout=120s")
                    e.val["v2_s"] = since()
                    assert api("GET", "me", a).headers["X-Version"] == "v2"
                    time.sleep(3)
                finally:
                    k("rollout", "undo", "deploy/backend")
                    k("rollout", "status", "deploy/backend", "--timeout=120s")
                    e.val["rollback_complete_s"] = since()
                assert api("GET", "me", a).headers["X-Version"] == "v1"
            time.sleep(3)
            assert api("GET", "meetings/" + m["id"], a).json() == m
        finally:
            end.set()
            thread.join()
            rows = list(csv.DictReader((e.dir / "requests.csv").open()))
            failures = [x for x in rows if x["consistent"] != "True"]
            e.val.update(
                success=len(rows) - len(failures),
                failed=len(failures),
                versions=sorted(set(x["version"] for x in rows)),
                after=ready(),
            )
            if failures:
                e.val["first_to_last_failure_s"] = round(
                    float(failures[-1]["seconds"]) - float(failures[0]["seconds"]), 2
                )
        e.finish(
            f"Record intact. {len(failures)} of {len(rows)} request samples failed.",
            "Endpoint convergence and ingress placement affect interruption. Only application recovery was exercised.",
            "Partial" if failures or e.val.get("rescheduled_s", 1) == None else "Pass",
        )


if __name__ == "__main__":
    for kind in sys.argv[1:]:
        fault(kind)
