package app

import (
	"github.com/gin-gonic/gin"
	"golang.org/x/crypto/bcrypt"
	"net/mail"
	"strings"
	"time"
)

type account struct{ Email, Password, Name, Organization, Kind string }

func login(r *request) any {
	var a account
	r.bind(&a)
	var id, hash string
	e := r.row("select * from credential($1)", strings.ToLower(strings.TrimSpace(a.Email))).Scan(&id, &hash)
	require(e == nil && bcrypt.CompareHashAndPassword([]byte(hash), []byte(a.Password)) == nil, 401, "Invalid email or password")
	return gin.H{"token": r.session(id)}
}
func register(r *request) any {
	t := time.Now()
	var a account
	r.bind(&a)
	a.Email = strings.ToLower(strings.TrimSpace(a.Email))
	m, e := mail.ParseAddress(a.Email)
	require(e == nil && m.Address == a.Email && strings.TrimSpace(a.Name) != "" && strings.TrimSpace(a.Organization) != "" && len(a.Password) >= 12 && len(a.Password) <= 72 && len(a.Name) <= 120 && len(a.Organization) <= 160, 400, "Enter a valid email, owner, organization and 12–72 byte password")
	pw, e := bcrypt.GenerateFromPassword([]byte(a.Password), 10)
	check(e)
	var tenant, uid string
	check(r.row("select provision($1,$2,$3,$4,$5)", a.Organization, a.Kind, a.Name, a.Email, string(pw)).Scan(&tenant))
	check(r.row("select uid from credential($1)", a.Email).Scan(&uid))
	return gin.H{"token": r.session(uid), "workspace": tenant, "provision_ms": float64(time.Since(t).Microseconds()) / 1000}
}
func me(r *request) any {
	return gin.H{"name": r.name, "id": r.uid, "admin": r.admin, "spaces": r.list("select * from spaces()")}
}
func settings(r *request) any {
	return gin.H{"role": r.role, "members": r.list("select * from directory() order by name"), "settings": r.json("select row_to_json(s) from workspace_settings s where tenant_id=scope()"), "storage": usage(r)}
}
func member(r *request) any {
	require(r.role == "owner", 403, "Owner required")
	var m struct{ Email, Role string }
	r.bind(&m)
	require(m.Role == "member" || m.Role == "assistant" || m.Role == "executive", 400, "Invalid role")
	var id string
	check(r.row("select enroll($1,$2)", strings.ToLower(m.Email), m.Role).Scan(&id))
	return gin.H{"id": id}
}
func notifications(r *request) any {
	return r.list("select * from notifications where tenant_id=scope() order by id desc limit 100")
}
