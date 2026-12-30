package main

import (
	"context"
	"github.com/jackc/pgx/v5/pgxpool"
	"log"
	"mtb.local/lab/internal/app"
	"os"
)

func main() {
	db, e := pgxpool.New(context.Background(), os.Getenv("DB"))
	if e != nil {
		log.Fatal(e)
	}
	defer db.Close()
	if e = app.Seed(db); e != nil {
		log.Fatal(e)
	}
}
