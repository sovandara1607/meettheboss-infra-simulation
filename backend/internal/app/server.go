package app

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net/http"
	"os"
	"strings"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/minio/minio-go/v7"
	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promauto"
	"github.com/prometheus/client_golang/prometheus/promhttp"
)

var Version = "v1"
var duration = promauto.NewHistogramVec(prometheus.HistogramOpts{Name: "mtb_seconds", Help: "Time through commit by endpoint", Buckets: []float64{.001, .0025, .005, .01, .025, .05, .1, .25, .5, 1, 2, 5, 10}}, []string{"route", "method", "class", "version"})

type Server struct {
	DB *pgxpool.Pool
	S  *minio.Client
}
type request struct {
	*Server
	*gin.Context
	ctx                     context.Context
	tx                      pgx.Tx
	uid, name, role, tenant string
	admin                   bool
	after, undo             func()
}
type handler func(*request) any
type problem struct {
	code    int
	message string
}

func require(ok bool, code int, msg string) {
	if !ok {
		panic(problem{code, msg})
	}
}
func check(err error) {
	if err != nil {
		panic(err)
	}
}
func (r *request) exec(s string, a ...any) int64 {
	tag, e := r.tx.Exec(r.ctx, s, a...)
	check(e)
	return tag.RowsAffected()
}
func (r *request) row(s string, a ...any) pgx.Row { return r.tx.QueryRow(r.ctx, s, a...) }
func (r *request) json(s string, a ...any) json.RawMessage {
	var v json.RawMessage
	check(r.row(s, a...).Scan(&v))
	return v
}
func (r *request) list(s string, a ...any) json.RawMessage {
	return r.json("select coalesce(json_agg(x),'[]') from ("+s+") x", a...)
}
func (r *request) bind(v any) { require(r.ShouldBindJSON(v) == nil, 400, "Check the form fields") }
func (r *request) editor() {
	require(r.role == "owner" || r.role == "assistant", 403, "Owner or administrative assistant required")
}
func (r *request) token() []byte {
	auth := r.GetHeader("Authorization")
	require(strings.HasPrefix(auth, "Bearer ") && len(auth) == 71, 401, "Sign in again")
	d := sha256.Sum256([]byte(auth[7:]))
	return d[:]
}
func (r *request) session(uid string) string {
	b := make([]byte, 32)
	_, e := rand.Read(b)
	check(e)
	t := hex.EncodeToString(b)
	d := sha256.Sum256([]byte(t))
	r.exec("select issue($1,$2)", uid, d[:])
	return t
}

type download struct {
	data       []byte
	name, kind string
}

func failure(c *gin.Context, v any) {
	p := problem{500, "Request could not be completed"}
	switch e := v.(type) {
	case problem:
		p = e
	case *pgconn.PgError:
		switch e.Code {
		case "23505":
			p = problem{409, "Already registered or duplicate record"}
		case "23503", "23514", "22P02", "22007", "22008", "P0002":
			p = problem{400, "Check the date, meeting or member"}
		default:
			log.Print(e.Code, e.Message)
		}
	case error:
		if errors.Is(e, pgx.ErrNoRows) {
			p = problem{404, "Record unavailable"}
		} else {
			log.Print(e)
		}
	default:
		log.Printf("unexpected %T", v)
	}
	c.JSON(p.code, gin.H{"error": p.message})
}
func (s *Server) wrap(level int, h handler) gin.HandlerFunc {
	return func(c *gin.Context) {
		t := time.Now()
		defer func() {
			duration.WithLabelValues(c.FullPath(), c.Request.Method, fmt.Sprint(c.Writer.Status()/100), Version).Observe(time.Since(t).Seconds())
		}()
		ctx, cancel := context.WithTimeout(c.Request.Context(), 15*time.Second)
		defer cancel()
		r := &request{Server: s, Context: c, ctx: ctx}
		defer func() {
			if v := recover(); v != nil {
				if r.undo != nil {
					r.undo()
				}
				failure(c, v)
			}
		}()
		c.Request.Body = http.MaxBytesReader(c.Writer, c.Request.Body, 6<<20)
		tx, e := s.DB.Begin(ctx)
		check(e)
		r.tx = tx
		defer tx.Rollback(context.Background())
		if level > 0 {
			e = r.row("select * from identify($1)", r.token()).Scan(&r.uid, &r.name, &r.admin)
			require(!errors.Is(e, pgx.ErrNoRows), 401, "Session expired")
			check(e)
			r.exec("select set_config('mtb.user',$1,true)", r.uid)
		}
		if level == 2 {
			r.tenant = c.GetHeader("X-Workspace")
			require(len(r.tenant) == 36, 403, "Select a workspace")
			r.exec("select set_config('mtb.tenant',$1,true)", r.tenant)
			e = r.row("select role from memberships join tenants on id=tenant_id where tenant_id=scope() and user_id=actor() and memberships.active and tenants.active").Scan(&r.role)
			require(!errors.Is(e, pgx.ErrNoRows), 403, "Workspace access denied")
			check(e)
		}
		result := h(r)
		if level == 2 && c.Request.Method != "GET" {
			r.exec("insert into audit_logs values(scope(),actor(),$1,now())", c.Request.Method+" "+c.FullPath())
		}
		check(tx.Commit(ctx))
		r.undo = nil
		if r.after != nil {
			r.after()
		}
		if f, ok := result.(download); ok {
			c.Header("Content-Disposition", "attachment; filename=\""+f.name+"\"")
			c.Data(200, f.kind, f.data)
		} else {
			c.JSON(200, result)
		}
	}
}
func (s *Server) Router() *gin.Engine {
	gin.SetMode(gin.ReleaseMode)
	g := gin.New()
	g.Use(func(c *gin.Context) {
		c.Header("X-Instance", os.Getenv("HOSTNAME"))
		c.Header("X-Version", Version)
		c.Header("Cache-Control", "no-store")
		c.Header("X-Content-Type-Options", "nosniff")
		c.Next()
	})
	g.GET("/live", func(c *gin.Context) { c.String(200, "live") })
	g.GET("/ready", func(c *gin.Context) {
		ctx, cancel := context.WithTimeout(c, 2*time.Second)
		defer cancel()
		if s.DB.Ping(ctx) != nil {
			c.Status(503)
			return
		}
		c.Status(200)
	})
	g.GET("/metrics", gin.WrapH(promhttp.Handler()))
	for path, fn := range map[string]handler{"login": login, "register": register} {
		g.POST("/api/"+path, s.wrap(0, fn))
	}
	g.GET("/api/me", s.wrap(1, me))
	g.POST("/api/logout", s.wrap(1, func(r *request) any { r.exec("select revoke_session($1)", r.token()); return true }))
	g.GET("/api/infra", s.wrap(1, infra))
	for path, fn := range map[string]handler{"settings": settings, "meetings": meetings, "meetings/:id": detail, "files": files, "files/:id": fetch, "reports": reports, "notifications": notifications, "imports": imports} {
		g.GET("/api/"+path, s.wrap(2, fn))
	}
	for path, fn := range map[string]handler{"members": member, "meetings": save, "files": upload, "imports": csvImport} {
		g.POST("/api/"+path, s.wrap(2, fn))
	}
	g.PUT("/api/meetings/:id", s.wrap(2, save))
	g.DELETE("/api/meetings/:id", s.wrap(2, cancelMeeting))
	g.DELETE("/api/files/:id", s.wrap(2, remove))
	return g
}
