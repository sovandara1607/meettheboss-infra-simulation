package app

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/minio/minio-go/v7"
	"github.com/minio/minio-go/v7/pkg/credentials"
)

const bucket = "mtb-attachments"

func Store() *minio.Client {
	s, e := minio.New(os.Getenv("S3"), &minio.Options{Creds: credentials.NewStaticV4(os.Getenv("KEY"), os.Getenv("SECRET"), ""), Region: "us-east-1", BucketLookup: minio.BucketLookupPath})
	if e != nil {
		panic(e)
	}
	return s
}
func put(ctx context.Context, s *minio.Client, key string, b []byte) error {
	_, e := s.PutObject(ctx, bucket, key, bytes.NewReader(b), int64(len(b)), minio.PutObjectOptions{ContentType: "application/octet-stream", DisableMultipart: true})
	return e
}
func Seed(db *pgxpool.Pool) error {
	ctx, cancel := context.WithTimeout(context.Background(), 45*time.Second)
	defer cancel()
	s := Store()
	if ok, e := s.BucketExists(ctx, bucket); e != nil {
		return e
	} else if !ok {
		if e = s.MakeBucket(ctx, bucket, minio.MakeBucketOptions{Region: "us-east-1"}); e != nil {
			return e
		}
	}
	tx, e := db.Begin(ctx)
	if e != nil {
		return e
	}
	defer tx.Rollback(ctx)
	for _, letter := range []string{"a", "b", "c"} {
		var tenant, id string
		e = tx.QueryRow(ctx, "select tenant_id from memberships join users on user_id=users.id where email=$1 and role='owner'", "owner@"+letter+".test").Scan(&tenant)
		if e != nil {
			return e
		}
		for i := 1; i <= 2; i++ {
			b := []byte(fmt.Sprintf("Synthetic meeting notes for workspace %s, sample %d.\n", letter, i))
			name := fmt.Sprintf("notes-%d.txt", i)
			e = tx.QueryRow(ctx, "select id from files where tenant_id=$1 and name=$2 limit 1", tenant, name).Scan(&id)
			if e != nil {
				e = tx.QueryRow(ctx, "insert into files(tenant_id,meeting_id,name,size) select tenant_id,id,$2,$3 from meetings where tenant_id=$1 order by start_time limit 1 offset $4 returning id", tenant, name, len(b), i-1).Scan(&id)
				if e != nil {
					return e
				}
				if _, e = tx.Exec(ctx, "update storage_usage set used=used+$2 where tenant_id=$1", tenant, len(b)); e != nil {
					return e
				}
				if e = put(ctx, s, tenant+"/"+id, b); e != nil {
					return e
				}
			}
			key := tenant + "/" + id
			if _, e = s.StatObject(ctx, bucket, key, minio.StatObjectOptions{}); e != nil {
				return e
			}
			resp, e := http.Get("http://" + os.Getenv("S3") + "/" + bucket + "/" + key)
			if e != nil {
				return e
			}
			io.Copy(io.Discard, resp.Body)
			resp.Body.Close()
			if resp.StatusCode != 403 && resp.StatusCode != 401 {
				return errors.New("anonymous access check failed: " + resp.Status)
			}
			fmt.Println(letter, name, "signed OK, anonymous", resp.Status)
		}
	}
	return tx.Commit(ctx)
}
