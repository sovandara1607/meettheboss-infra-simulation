package app

import (
	"context"
	"encoding/json"
	"github.com/gin-gonic/gin"
	"github.com/minio/minio-go/v7"
	"io"
	"log"
	"path/filepath"
	"regexp"
	"time"
)

func usage(r *request) json.RawMessage {
	return r.json("select json_build_object('used',used,'quota',quota) from storage_usage where tenant_id=scope()")
}
func files(r *request) any {
	return gin.H{"storage": usage(r), "items": r.list("select f.*,m.title from files f join meetings m on m.tenant_id=f.tenant_id and m.id=f.meeting_id where f.tenant_id=scope() order by name")}
}

var unsafe = regexp.MustCompile("[^a-zA-Z0-9._ -]")

func (r *request) file() (string, []byte) {
	f, h, e := r.Request.FormFile("file")
	require(e == nil, 400, "Select a file under 5 MiB")
	defer f.Close()
	b, e := io.ReadAll(io.LimitReader(f, 5<<20+1))
	require(e == nil && len(b) > 0 && len(b) <= 5<<20, 413, "File must be 1 byte to 5 MiB")
	return unsafe.ReplaceAllString(filepath.Base(h.Filename), "_"), b
}
func (r *request) cleanup(key string) func() {
	return func() {
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		if e := r.S.RemoveObject(ctx, bucket, key, minio.RemoveObjectOptions{}); e != nil {
			log.Print("object cleanup failed", e)
		}
	}
}
func upload(r *request) any {
	r.editor()
	name, b := r.file()
	var id string
	n := r.exec("update storage_usage set used=used+$1 where tenant_id=scope() and used+$1<=quota", len(b))
	require(n == 1, 413, "Workspace quota exceeded")
	check(r.row("insert into files(tenant_id,meeting_id,name,size) values(scope(),$1,$2,$3) returning id", r.PostForm("meeting_id"), name, len(b)).Scan(&id))
	key := r.tenant + "/" + id
	r.undo = r.cleanup(key)
	check(put(r.ctx, r.S, key, b))
	return gin.H{"id": id, "storage": usage(r)}
}
func fetch(r *request) any {
	var name, id string
	check(r.row("select name,id from files where tenant_id=scope() and id=$1", r.Param("id")).Scan(&name, &id))
	f, e := r.S.GetObject(r.ctx, bucket, r.tenant+"/"+id, minio.GetObjectOptions{})
	check(e)
	defer f.Close()
	b, e := io.ReadAll(io.LimitReader(f, 5<<20))
	check(e)
	return download{b, name, "application/octet-stream"}
}
func remove(r *request) any {
	r.editor()
	var size int64
	var id string
	check(r.row("delete from files where tenant_id=scope() and id=$1 returning size,id", r.Param("id")).Scan(&size, &id))
	r.exec("update storage_usage set used=used-$1 where tenant_id=scope()", size)
	r.after = r.cleanup(r.tenant + "/" + id)
	return usage(r)
}
