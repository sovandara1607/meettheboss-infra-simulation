package app

import (
	"context"
	"encoding/json"
	"fmt"
	"github.com/jackc/pgx/v5/pgxpool"
	"net/http/httptest"
	"os"
	"strings"
	"testing"
	"time"
)

func TestPool(t *testing.T) {
	dsn := os.Getenv("TEST_DB")
	if dsn == "" {
		t.Skip("private database required")
	}
	ctx := context.Background()
	db, e := pgxpool.New(ctx, dsn)
	if e != nil {
		t.Fatal(e)
	}
	defer db.Close()
	var role string
	if e = db.QueryRow(ctx, "select current_user").Scan(&role); e != nil || role != "mtb_runtime" {
		t.Fatal("wrong role", e)
	}
	s := Server{DB: db}
	h := s.Router()
	call := func(method, path, token, tenant, body string, status int) string {
		w := httptest.NewRecorder()
		req := httptest.NewRequest(method, "/api/"+path, strings.NewReader(body))
		req.Header.Set("Authorization", "Bearer "+token)
		req.Header.Set("X-Workspace", tenant)
		h.ServeHTTP(w, req)
		if w.Code != status {
			t.Fatalf("%s expected %d got %d %s", path, status, w.Code, w.Body.String())
		}
		return w.Body.String()
	}
	type login struct{ Token, Workspace string }
	var a, b login
	for i, l := range []*login{&a, &b} {
		body := fmt.Sprintf(`{"organization":"Lab test %d","name":"Tester","kind":"Other","email":"test-%d-%d@lab.test","password":"%s"}`, i, i, time.Now().UnixNano(), os.Getenv("TEST_PASSWORD"))
		if e = json.Unmarshal([]byte(call("POST", "register", "", "", body, 200)), l); e != nil {
			t.Fatal(e)
		}
		call("POST", "register", "", "", body, 409)
	}
	call("GET", "meetings", a.Token, b.Workspace, "", 403)
	call("POST", "meetings", a.Token, a.Workspace, `{"title":"Only A","start_time":"2030-01-01T10:00:00Z","end_time":"2030-01-01T11:00:00Z"}`, 200)
	for i := 0; i < 10; i++ {
		if !strings.Contains(call("GET", "meetings", a.Token, a.Workspace, "", 200), "Only A") || call("GET", "meetings", b.Token, b.Workspace, "", 200) != "[]" {
			t.Fatal("pool leak")
		}
	}
	for _, path := range []string{"settings", "reports", "reports?format=csv", "notifications", "imports", "files", "me", "meetings?from=2026-01-01"} {
		call("GET", path, a.Token, a.Workspace, "", 200)
	}
	call("POST", "logout", a.Token, "", "", 200)
	call("GET", "me", a.Token, "", "", 401)
}
