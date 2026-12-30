package app

import (
	"encoding/json"
	"github.com/gin-gonic/gin"
	"net/http"
	"time"
)

func infra(r *request) any {
	require(r.admin, 403, "Lab administrator required")
	data := gin.H{"totals": r.json("select totals()")}
	client := http.Client{Timeout: 4 * time.Second}
	res, e := client.Get("http://observer.mtb-monitoring:8080/state")
	if e == nil {
		defer res.Body.Close()
		var state json.RawMessage
		if res.StatusCode == 200 && json.NewDecoder(res.Body).Decode(&state) == nil {
			data["state"] = state
		}
	}
	return data
}
