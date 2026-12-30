package app

import (
	"bytes"
	"encoding/csv"
	"encoding/json"
	"fmt"
	"github.com/gin-gonic/gin"
	"io"
	"strings"
	"time"
)

type meeting struct {
	Title, Description, Location string
	Start                        time.Time `json:"start_time"`
	End                          time.Time `json:"end_time"`
	Participants                 []string
}

func (m meeting) valid() bool {
	return strings.TrimSpace(m.Title) != "" && len([]rune(m.Title)) <= 180 && !m.Start.IsZero() && m.End.After(m.Start)
}

const columns = `select m.*,u.name organizer_name,
 case when status='cancelled' then 'cancelled' when end_time<=now() then 'completed' when start_time<=now() then 'in progress' else 'upcoming' end phase,
 array(select user_id from meeting_participants p where p.tenant_id=m.tenant_id and p.meeting_id=m.id) participants
 from meetings m join directory() u on m.organizer=u.id where m.tenant_id=scope()`
const dates = ` and ($1::date is null or m.start_time >= $1::date) and ($2::date is null or m.start_time < $2::date+1)`

func (r *request) rangeArgs() []any {
	a := make([]any, 2)
	for i, k := range []string{"from", "to"} {
		if s := r.Query(k); s != "" {
			v, e := time.Parse("2006-01-02", s)
			require(e == nil, 400, "Invalid date")
			a[i] = v
		}
	}
	return a
}
func meetings(r *request) any {
	clause := map[string]string{"past": " and end_time<=now()", "upcoming": " and start_time>now() and status='scheduled'", "cancelled": " and status='cancelled'"}[r.Query("when")]
	return r.list(columns+dates+clause+" and (title ilike '%'||$3||'%' or description ilike '%'||$3||'%') order by start_time limit 500", append(r.rangeArgs(), r.Query("q"))...)
}
func detail(r *request) any {
	return r.json("select row_to_json(x) from ("+columns+" and m.id=$1) x", r.Param("id"))
}
func (r *request) notify(action, title string) {
	r.exec("insert into notifications(tenant_id,message) values(scope(),$1)", action+" · "+title)
}

const insertMeeting = `insert into meetings(tenant_id,organizer,title,description,location,start_time,end_time) values(scope(),actor(),$1,$2,$3,$4,$5)`

func save(r *request) any {
	r.editor()
	var m meeting
	r.bind(&m)
	require(m.valid(), 400, "Enter a title and a valid time range")
	id := r.Param("id")
	action := "Created"
	args := []any{strings.TrimSpace(m.Title), m.Description, m.Location, m.Start, m.End}
	if id == "" {
		check(r.row(insertMeeting+" returning id", args...).Scan(&id))
	} else {
		n := r.exec("update meetings set title=$1,description=$2,location=$3,start_time=$4,end_time=$5 where tenant_id=scope() and id=$6 and status='scheduled'", append(args, id)...)
		require(n == 1, 404, "Meeting unavailable or cancelled")
		r.exec("delete from meeting_participants where tenant_id=scope() and meeting_id=$1", id)
		action = "Updated"
	}
	for _, u := range m.Participants {
		n := r.exec("insert into meeting_participants select scope(),$1,user_id from memberships where tenant_id=scope() and active and user_id=$2", id, u)
		require(n == 1, 400, "Unknown participant")
	}
	r.notify(action, m.Title)
	return gin.H{"id": id}
}
func cancelMeeting(r *request) any {
	r.editor()
	var title string
	check(r.row("update meetings set status='cancelled' where tenant_id=scope() and id=$1 and status='scheduled' returning title", r.Param("id")).Scan(&title))
	r.notify("Cancelled", title)
	return true
}
func imports(r *request) any {
	return r.list("select * from import_history where tenant_id=scope() order by created desc limit 20")
}
func csvImport(r *request) any {
	r.editor()
	t := time.Now()
	_, b := r.file()
	c := csv.NewReader(bytes.NewReader(b))
	header, e := c.Read()
	require(e == nil && strings.Join(header, ",") == "title,start_time,end_time,location,description", 400, "Use the sample CSV header")
	bad := []gin.H{}
	ok := 0
	for i := 2; ; i++ {
		row, e := c.Read()
		if e == io.EOF {
			break
		}
		require(i <= 1001, 400, "Maximum 1000 rows")
		msg := "Invalid columns"
		if e == nil {
			s, _ := time.Parse(time.RFC3339, row[1])
			end, _ := time.Parse(time.RFC3339, row[2])
			m := meeting{Title: strings.TrimSpace(row[0]), Start: s, End: end}
			msg = "Invalid title or dates"
			if m.valid() {
				if r.exec(insertMeeting+" on conflict do nothing", m.Title, row[4], row[3], s, end) == 1 {
					r.notify("Imported", m.Title)
					ok++
					continue
				}
				msg = "Duplicate title and start"
			}
		}
		bad = append(bad, gin.H{"row": i, "reason": msg})
	}
	ms := float64(time.Since(t).Microseconds()) / 1000
	r.exec("insert into import_history(tenant_id,accepted,rejected,elapsed_ms) values(scope(),$1,$2,$3)", ok, len(bad), ms)
	return gin.H{"accepted": ok, "rejected": len(bad), "errors": bad, "elapsed_ms": ms}
}
func reports(r *request) any {
	q := "with filtered as (select * from meetings m where m.tenant_id=scope()" + dates + ") "
	a := r.rangeArgs()
	counts := r.json(q+`select json_build_object('total',count(*),'upcoming',count(*) filter(where status='scheduled' and start_time>now()),'completed',count(*) filter(where status='scheduled' and end_time<=now()),'cancelled',count(*) filter(where status='cancelled'),'participations',(select count(*) from filtered join meeting_participants p using(tenant_id) where filtered.id=p.meeting_id),'people',(select count(distinct user_id) from filtered join meeting_participants p using(tenant_id) where filtered.id=p.meeting_id)) from filtered`, a...)
	months := r.list(q+"select to_char(start_time,'YYYY-MM') AS month,count(*) meetings from filtered group by 1 order by 1", a...)
	storage := usage(r)
	if r.Query("format") == "csv" {
		var b bytes.Buffer
		w := csv.NewWriter(&b)
		w.Write([]string{"metric", "value"})
		for _, v := range []json.RawMessage{counts, storage} {
			var fields map[string]int64
			check(json.Unmarshal(v, &fields))
			for k, n := range fields {
				w.Write([]string{k, fmt.Sprint(n)})
			}
		}
		var rows []struct {
			Month    string
			Meetings int
		}
		check(json.Unmarshal(months, &rows))
		for _, m := range rows {
			w.Write([]string{m.Month, fmt.Sprint(m.Meetings)})
		}
		w.Flush()
		return download{b.Bytes(), "report.csv", "text/csv"}
	}
	return gin.H{"counts": counts, "months": months, "storage": storage}
}
