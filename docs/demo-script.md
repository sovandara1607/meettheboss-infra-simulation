# Ten-minute supervisor demonstration

Use synthetic data only. Before class run `make start`, `make status`, `make accounts` and `make report`. Keep credentials off the projector. Wait for two ready API pods. Prepare the administrator page and Grafana in separate tabs, web in a new window, and /mobile/ beside it at phone width. Keep results/README.md, scaling.svg, comparison.html and the worker evidence available offline. Have a short, new meeting title and unused .test address ready.

| Time | Presenter | Action and explanation |
|---|---|---|
| 0:00–0:45 | A | Show the architecture diagram. Three organizations use the same API and database. This is an independent infrastructure experiment. |
| 0:45–1:35 | A | In a fresh web tab open /register/. Register Fourth Demo College with an unused synthetic email and a temporary password. Point out the activation time, empty meetings, one owner and 10 MiB quota. |
| 1:35–2:15 | A | Use the seeded A and B owner accounts in separate tabs. Search for Government Demo Institution in A, then B. Show the API isolation report. The server checks membership even if the browser changes an ID. |
| 2:15–3:35 | A | Sign in to A on web and as user1@a.test on mobile. Search a unique keyword in both Meetings lists. Create a future meeting containing the keyword. Wait one poll. Change its title on mobile, keeping the keyword. Show the updated web row and notification. |
| 3:35–4:25 | A | Upload a small synthetic text file under Files. Download it. Show quota, monthly counts and report export. Explain that database rows and object bytes have different recovery needs. |
| 4:25–5:10 | B | Show `make status` and /infra/. Explain the server, workers, two copies and the responding pod. These are containers sharing one laptop. |
| 5:10–5:45 | B | Run `make test-normal`. Show the alternating response identifiers in its summary. Explain why both can read a meeting. |
| 5:45–6:20 | B | Run `make test-healing`. Point out the new pod name, recovery time and successful and failed probes. Do this before adding load. |
| 6:20–7:40 | B | Run `make test-autoscaling`. Leave it running. Show rising CPU, desired count and ready pods. The recorded run first showed extra capacity after about 38 s and five pods after about 54 s. Use the recorded chart if live timing differs. |
| 7:40–8:35 | B | Open Grafana. Show API traffic, errors and CPU versus target. Explain why a fresh pod can have pending metrics. |
| 8:35–9:20 | B | Compare the fixed and elastic trials. Use recorded worker-failure data instead of interrupting the live presentation. Mention the 22 failed requests. |
| 9:20–10:00 | Both | Show the cooldown trace. The recorded return to two took about 91 s after load. State what was measured locally and what still needs independent hosts, backups and real users. |

If live scaling is slow, acknowledge the current count. Never force a replica count and present it as HPA. For a failed internet connection use the already running lab or offline evidence. Each student should be able to explain at least one measurement and one limitation.

See [panel questions](panel-questions.md).
