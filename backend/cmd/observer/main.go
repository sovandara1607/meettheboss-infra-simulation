// A read-only adapter. No user input reaches Kubernetes or PromQL.
package main

import (
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"fmt"
	"log"
	"math"
	"net/http"
	"net/url"
	"os"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

type obj = map[string]any

var client = &http.Client{Timeout: 3 * time.Second}

const sa = "/var/run/secrets/kubernetes.io/serviceaccount/"
const app = "/api/v1/namespaces/mtb-app/"
const metrics = "/apis/metrics.k8s.io/v1beta1/"

func get(path string) obj {
	req, e := http.NewRequest("GET", "https://kubernetes.default.svc"+path, nil)
	if e != nil {
		panic(e)
	}
	token, _ := os.ReadFile(sa + "token")
	req.Header.Set("Authorization", "Bearer "+string(token))
	res, e := client.Do(req)
	if e != nil {
		log.Print(e)
		return nil
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		log.Print(path, res.Status)
		return nil
	}
	var x obj
	if json.NewDecoder(res.Body).Decode(&x) != nil {
		return nil
	}
	return x
}
func at(o obj, path string) any {
	var a any = o
	for _, p := range strings.Split(path, ".") {
		v, _ := a.(obj)
		a = v[p]
	}
	return a
}
func items(o obj, key string) []obj {
	a, _ := at(o, key).([]any)
	res := []obj{}
	for _, v := range a {
		if m, ok := v.(obj); ok {
			res = append(res, m)
		}
	}
	return res
}
func qty(v any, cpu bool) any {
	if v == nil {
		return nil
	}
	s := fmt.Sprint(v)
	scale := 1.0
	for unit, f := range map[string]float64{"n": 1e-9, "u": 1e-6, "m": 1e-3, "Ki": 1024, "Mi": 1048576, "Gi": 1073741824} {
		if strings.HasSuffix(s, unit) {
			scale = f
			s = strings.TrimSuffix(s, unit)
			break
		}
	}
	n, e := strconv.ParseFloat(s, 64)
	if e != nil {
		return nil
	}
	if cpu {
		return n * scale * 1000
	}
	return n * scale / 1048576
}
func query(q string) any {
	res, e := http.Get("http://prometheus:9090/api/v1/query?query=" + url.QueryEscape(q))
	if e != nil {
		return nil
	}
	defer res.Body.Close()
	var data struct {
		Data struct{ Result []struct{ Value []any } }
	}
	if json.NewDecoder(res.Body).Decode(&data) != nil || len(data.Data.Result) == 0 {
		return nil
	}
	v := data.Data.Result[0].Value
	if len(v) != 2 {
		return nil
	}
	n, e := strconv.ParseFloat(fmt.Sprint(v[1]), 64)
	if e != nil || math.IsNaN(n) || math.IsInf(n, 0) {
		return nil
	}
	return n
}
func observe() (obj, string) {
	nodes := get("/api/v1/nodes")
	pods := get(app + "pods?labelSelector=app%3Dbackend")
	deploy := get("/apis/apps/v1/namespaces/mtb-app/deployments/backend")
	h := get("/apis/autoscaling/v2/namespaces/mtb-app/horizontalpodautoscalers/backend")
	var b strings.Builder
	data := obj{"cluster": "meettheboss-lab", "at": time.Now().UTC(), "current": at(deploy, "status.replicas"), "desired": at(deploy, "spec.replicas"), "min": at(h, "spec.minReplicas"), "max": at(h, "spec.maxReplicas"), "recommendation": at(h, "status.desiredReplicas")}
	for _, m := range items(h, "spec.metrics") {
		data["target"] = at(m, "resource.target.averageUtilization")
	}
	for _, m := range items(h, "status.currentMetrics") {
		data["utilization"] = at(m, "resource.current.averageUtilization")
	}
	for _, key := range []string{"current", "desired", "target", "utilization", "recommendation"} {
		if data[key] != nil {
			fmt.Fprintf(&b, "mtb_%s %v\n", key, data[key])
		}
	}
	for _, kind := range []string{"node", "pod"} {
		src, path := nodes, "nodes"
		if kind == "pod" {
			src, path = pods, "namespaces/mtb-app/pods?labelSelector=app%3Dbackend"
		}
		usage := map[string]obj{}
		for _, m := range items(get(metrics+path), "items") {
			v := m
			if kind == "pod" {
				for _, c := range items(m, "containers") {
					if c["name"] == "backend" {
						v = c
					}
				}
			}
			usage[fmt.Sprint(at(m, "metadata.name"))] = v
		}
		rows := []obj{}
		for _, m := range items(src, "items") {
			name := fmt.Sprint(at(m, "metadata.name"))
			u := usage[name]
			x := obj{"name": name, "created": at(m, "metadata.creationTimestamp"), "phase": at(m, "status.phase"), "node": at(m, "spec.nodeName"), "cpu": qty(at(u, "usage.cpu"), true), "memory": qty(at(u, "usage.memory"), false)}
			for _, c := range items(m, "status.conditions") {
				if c["type"] == "Ready" {
					x["ready"] = c["status"] == "True"
					x["status"] = c["status"]
				}
			}
			for _, c := range items(m, "status.containerStatuses") {
				x["restarts"] = c["restartCount"]
				x["image"] = c["image"]
			}
			if x["ready"] != nil {
				n := 0
				if x["ready"] == true {
					n = 1
				}
				fmt.Fprintf(&b, "mtb_%s_ready{name=%q} %d\n", kind, name, n)
			}
			for _, key := range []string{"cpu", "memory"} {
				if x[key] != nil {
					fmt.Fprintf(&b, "mtb_%s_%s{name=%q} %v\n", kind, key, name, x[key])
				}
			}
			rows = append(rows, x)
		}
		if src != nil {
			data[kind+"s"] = rows
		}
	}
	events := []obj{}
	ev := get(app + "events")
	for _, e := range items(ev, "items") {
		if e["reason"] == "SuccessfulRescale" || e["reason"] == "ScalingReplicaSet" {
			t := e["lastTimestamp"]
			if t == nil {
				t = at(e, "metadata.creationTimestamp")
			}
			events = append(events, obj{"time": t, "message": e["message"]})
		}
	}
	sort.Slice(events, func(i, j int) bool { return fmt.Sprint(events[i]["time"]) > fmt.Sprint(events[j]["time"]) })
	if ev != nil {
		data["events"] = events[:min(8, len(events))]
	}
	return data, b.String()
}
func main() {
	pem, e := os.ReadFile(sa + "ca.crt")
	if e != nil {
		log.Fatal(e)
	}
	ca := x509.NewCertPool()
	ca.AppendCertsFromPEM(pem)
	client.Transport = &http.Transport{TLSClientConfig: &tls.Config{RootCAs: ca, MinVersion: tls.VersionTLS12}}
	http.DefaultClient.Timeout = 2 * time.Second
	var mu sync.RWMutex
	var state []byte
	var metricsText string
	go func() {
		for {
			x, m := observe()
			if os.Getenv("LIGHT") != "1" {
				rate := "sum(rate(mtb_seconds_count[1m]))"
				for name, q := range map[string]string{"rps": rate, "avg": "1000*sum(rate(mtb_seconds_sum[1m]))/" + rate, "p95": "1000*histogram_quantile(0.95,sum by(le)(rate(mtb_seconds_bucket[1m])))", "errors": `100*(sum(rate(mtb_seconds_count{class=~"4|5"}[1m])) or vector(0))/` + rate} {
					x[name] = query(q)
				}
			}
			raw, _ := json.Marshal(x)
			mu.Lock()
			state = raw
			metricsText = m
			mu.Unlock()
			time.Sleep(5 * time.Second)
		}
	}()
	http.HandleFunc("/state", func(w http.ResponseWriter, r *http.Request) {
		mu.RLock()
		defer mu.RUnlock()
		if len(state) == 0 {
			w.WriteHeader(503)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		w.Write(state)
	})
	http.HandleFunc("/metrics", func(w http.ResponseWriter, r *http.Request) {
		mu.RLock()
		defer mu.RUnlock()
		w.Header().Set("Content-Type", "text/plain; version=0.0.4")
		fmt.Fprint(w, metricsText)
	})
	log.Fatal(http.ListenAndServe(":8080", nil))
}
