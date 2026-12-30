from evidence import *
from concurrent.futures import ThreadPoolExecutor


def normal():
    with Experiment(
        "01-normal",
        "Check load balancing and shared records",
        "Can both copies read one workspace?",
        "Log in once and read the same record 20 times.",
        "Two ready replicas serve the same meeting.",
    ) as e:
        a = login()
        assert len(ready()) == 2
        m = api("GET", "meetings", a).json()[0]
        names = []
        for _ in range(20):
            res = api("GET", "meetings/" + m["id"], a)
            assert res.json() == m
            names.append(res.headers["X-Instance"])
        e.val.update(instances=names)
        assert len(set(names)) == 2
        e.finish(
            "Both pods returned the same record.",
            "Shared persistence lets the client switch replicas.",
        )


def provisioning():
    with Experiment(
        "02-provisioning",
        "Activate a fourth organization",
        "How much work is needed to provision a workspace?",
        "Compare app workload UIDs, register a synthetic owner and query defaults.",
        "One active owner, no meetings, 10 MiB free and unchanged workloads.",
    ) as e:

        def ids():
            return sorted(
                p["metadata"]["uid"] for p in resource("deployments,pods")["items"]
            )

        before = ids()
        a, t = register()
        e.val.update(t)
        s = api("GET", "settings", a).json()
        e.val.update(
            storage=s["storage"],
            timezone=s["settings"]["timezone"],
            role=s["role"],
            workloads_unchanged=ids() == before,
        )
        assert (
            e.val["workloads_unchanged"]
            and s["role"] == "owner"
            and len(s["members"]) == 1
            and s["storage"] == dict(used=0, quota=10485760)
        )
        assert (
            s["settings"]["timezone"] == "Asia/Phnom_Penh"
            and not api("GET", "meetings", a).json()
        )
        api("POST", "meetings", a, json=meeting("Owner permission check"))
        e.finish(
            "Owner created a meeting without a dedicated pod.",
            "Provisioning uses SQL inserts. Client latency includes transport and transaction commit.",
        )


def isolation():
    with Experiment(
        "03-isolation",
        "Enforce tenant and role boundaries",
        "Can a member access another organization?",
        "Exercise foreign IDs, workspace headers, reports, roles, notifications and one PostgreSQL session.",
        "Denied access, tenant-only results and clean transaction reuse.",
    ) as e:
        a, b = login(), login("owner@b.test")
        m = api("GET", "meetings", b).json()[0]
        f = api("GET", "files", b).json()["items"][0]
        path = "meetings/" + m["id"]
        for method, p, who, status, kw in [
            ("GET", path, a, 404, {}),
            ("PUT", path, a, 404, dict(json=meeting("Rejected"))),
            ("DELETE", path, a, 404, {}),
            ("GET", "files/" + f["id"], a, 404, {}),
            ("GET", "meetings", (a[0], b[1]), 403, {}),
            ("GET", "infra", a, 403, {}),
            (
                "POST",
                "meetings",
                (login("user5@a.test")[0], a[1]),
                403,
                dict(json=meeting("Rejected")),
            ),
        ]:
            res = api(method, p, who, status, **kw)
            e.val[method + " " + p + " expecting " + str(status)] = res.status_code
        assert api("GET", path, b).json() == m
        for endpoint in ("meetings", "notifications", "reports", "reports?format=csv"):
            assert "Government Demo Institution" not in api("GET", endpoint, a).text
        total = api("GET", "reports", a).json()["counts"]["total"]
        assert total == int(
            sql("select count(*) from meetings where tenant_id='" + a[1] + "'")
        )
        c, _ = register()
        api("POST", "members", c, json=dict(email="user9@a.test", role="member"))
        who = login("user9@a.test")[0]
        assert (
            api("GET", "meetings", (who, a[1])).json()
            and not api("GET", "meetings", (who, c[1])).json()
        )
        api("POST", "meetings", c, json=meeting("Only fourth"))
        assert (
            "Only fourth" not in api("GET", "notifications", (who, a[1])).text
            and "Only fourth" in api("GET", "notifications", (who, c[1])).text
        )
        e.val.update(
            report_total=total,
            workspace_switch=True,
            sql=sql(Path("backend/tests/isolation.sql").read_text()).splitlines()[-1],
        )
        e.finish(
            "All denied operations and scoped reads matched expectations.",
            "This checks logical isolation for the exercised paths. Shared CPU and memory can still affect both tenants.",
        )


def storage():
    with Experiment(
        "09-storage",
        "Enforce quota during concurrent writes",
        "Can parallel uploads overspend a quota?",
        "Set 12 bytes on a fresh workspace, send four 5-byte files concurrently, read and delete the accepted files.",
        "Two accepted, two rejected and zero used after deletion.",
    ) as e:
        a, _ = register()
        m = api("POST", "meetings", a, json=meeting("Attachment test")).json()
        import uuid

        sql(
            "update storage_usage set quota=12 where tenant_id='"
            + str(uuid.UUID(a[1]))
            + "'"
        )

        def post(i):
            return requests.post(
                URL + "/api/files",
                headers={"Authorization": "Bearer " + a[0], "X-Workspace": a[1]},
                files={"file": (str(i) + ".txt", b"hello")},
                data={"meeting_id": m["id"]},
                timeout=15,
            )

        with ThreadPoolExecutor(4) as pool:
            responses = list(pool.map(post, range(4)))
        e.val["statuses"] = sorted(r.status_code for r in responses)
        assert e.val["statuses"] == [200, 200, 413, 413], e.val
        files = api("GET", "files", a).json()
        assert files["storage"]["used"] == 10
        e.val["used"] = [10]
        for f in files["items"]:
            assert api("GET", "files/" + f["id"], a).content == b"hello"
            e.val["used"].append(api("DELETE", "files/" + f["id"], a).json()["used"])
        assert e.val["used"] == [10, 5, 0]
        e.finish(
            "Atomic quota updates held under concurrency.",
            "The row lock serializes changes within a tenant.",
        )


def imports():
    with Experiment(
        "CSV",
        "Validate imports, reports and participant changes",
        "Do invalid records affect reporting?",
        "Import both samples in a new workspace, search, edit, cancel and export.",
        "Duplicates and invalid rows rejected. Two valid records, one cancellation.",
    ) as e:
        a, _ = register()
        for name, ok, bad in [("mixed", 1, 3), ("valid", 1, 1)]:
            v = api(
                "POST",
                "imports",
                a,
                files={
                    "file": (
                        "input.csv",
                        Path("sample-data/" + name + ".csv").read_bytes(),
                    )
                },
            ).json()
            e.val[name] = v
            assert (v["accepted"], v["rejected"]) == (ok, bad)
        m = api("GET", "meetings?q=Planning&from=2027-08-01&to=2027-08-01", a).json()[0]
        m["participants"] = [api("GET", "me", a).json()["id"]]
        path = "meetings/" + m["id"]
        api("PUT", path, a, json=m)
        api("DELETE", path, a)
        v = api("GET", "reports", a).json()["counts"]
        e.val.update(v)
        assert v["total"] == 2 and v["cancelled"] == 1 and v["people"] == 1
        assert "total,2" in api("GET", "reports?format=csv", a).text
        e.finish(
            "Imports and analytics matched stored rows.",
            "A duplicate is a matching title and start in the same workspace.",
        )


if __name__ == "__main__":
    for name in sys.argv[1:]:
        globals()[name]()
