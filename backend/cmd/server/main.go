package main

import (
	"context"
	"github.com/jackc/pgx/v5/pgxpool"
	"log"
	"mtb.local/lab/internal/app"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"
)

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
	defer stop()
	db, e := pgxpool.New(ctx, os.Getenv("DB"))
	if e != nil {
		log.Fatal(e)
	}
	defer db.Close()
	s := app.Server{DB: db, S: app.Store()}
	srv := http.Server{Addr: ":8080", Handler: s.Router(), ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 20 * time.Second, WriteTimeout: 25 * time.Second, IdleTimeout: 60 * time.Second}
	go func() {
		if e := srv.ListenAndServe(); e != http.ErrServerClosed {
			log.Fatal(e)
		}
	}()
	<-ctx.Done()
	drain, cancel := context.WithTimeout(context.Background(), 18*time.Second)
	defer cancel()
	if e = srv.Shutdown(drain); e != nil {
		log.Print(e)
	}
}
