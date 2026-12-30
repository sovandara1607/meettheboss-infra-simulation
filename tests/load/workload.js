import http from "k6/http";
import { sleep, check } from "k6";
const base = "http://127.0.0.1:18080/api/";
const peak = Number(__ENV.PEAK);
if (![2, 5, 25, 50, 100].includes(peak)) throw Error("Unsupported profile");
const stages = JSON.parse(__ENV.PROFILE);
export const options = {
  stages,
  vus: 1,
  discardResponseBodies: true,
  maxRedirects: 0,
  summaryTrendStats: ["avg", "p(95)", "p(99)", "max"],
  thresholds: { http_req_failed: ["rate<0.02"] },
};
const params = {
  headers: {
    Authorization: "Bearer " + __ENV.SESSION,
    "X-Workspace": __ENV.SPACE,
    "Content-Type": "application/json",
  },
  timeout: "5s",
};
const routes = [
  "meetings",
  "meetings?q=review%202",
  "reports",
  "meetings?from=2026-01-01&to=2029-12-31",
  "meetings?when=upcoming",
];
export default function () {
  let r;
  if (__ENV.WRITES === "yes" && __VU === 1 && __ITER % 60 === 0) {
    const start = Date.now() + 3600000;
    r = http.post(
      base + "meetings",
      JSON.stringify({
        title: "Load rehearsal " + start,
        start_time: new Date(start).toISOString(),
        end_time: new Date(start + 900000).toISOString(),
      }),
      params,
    );
  } else r = http.get(base + routes[(__VU + __ITER) % routes.length], params);
  check(r, { "authorized response": (r) => r.status === 200 });
  sleep(0.045);
}
