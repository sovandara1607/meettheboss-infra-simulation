"""Exercise the normal stop and start commands while preserving a real record and object."""

from evidence import *
from lab import stop, start
from deploy import retry


def persistence():
    verify()
    a = login("owner@b.test")
    sample = api("GET", "meetings", a).json()[0]
    attachment = api("GET", "files", a).json()["items"][0]

    def state():
        record = api("GET", "meetings/" + sample["id"], a).json()
        record.pop("phase", None)
        raw = api("GET", "files/" + attachment["id"], a).content
        return dict(
            record=hashlib.sha256(
                json.dumps(record, sort_keys=True).encode()
            ).hexdigest(),
            file=hashlib.sha256(raw).hexdigest(),
            records=api("GET", "reports", a).json()["counts"]["total"],
        )

    before = state()
    # Keep the sampler offline during the planned full outage.
    t = time.monotonic()
    stop()
    for name in [
        "mtb-lab-db",
        "mtb-lab-store",
        CTX + "-agent-0",
        CTX + "-agent-1",
        CTX + "-server-0",
    ]:
        assert run("docker", "inspect", "-f", "{{.State.Running}}", name) == "false"
    stopped = time.monotonic()
    start()
    retry(lambda: len(ready()) == 2)
    with Experiment(
        "lifecycle",
        "Verify persistence across a planned stop",
        "What survives a lab restart?",
        "Hash a tenant B record and attachment. Stop the five containers and check their state, start the full lab and use the original session to fetch the same objects.",
        "The meeting, file content, count and session survive. Resource sampling resumes after the planned outage.",
    ) as e:
        e.val.update(
            before=before,
            after=state(),
            stop_seconds=round(stopped - t, 2),
            start_seconds=round(time.monotonic() - stopped, 2),
        )
        assert before == e.val["after"]
        e.finish(
            "Same session, record, count and attachment bytes after restart.",
            "Named volumes protect this planned stop. They do not protect against loss of the machine.",
        )


if __name__ == "__main__":
    persistence()
