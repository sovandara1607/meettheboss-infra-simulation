package main

import (
	"context"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"
)

func main() {
	s := http.Server{Addr: ":8080", Handler: http.FileServer(http.Dir("/site")), ReadHeaderTimeout: 5 * time.Second}
	go func() {
		if e := s.ListenAndServe(); e != http.ErrServerClosed {
			log.Fatal(e)
		}
	}()
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	<-ctx.Done()
	s.Shutdown(context.Background())
}
