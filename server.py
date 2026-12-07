"""Simple PES University / College Portal backend using Python standard library + SQLite."""

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs, urlparse

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "pes.db"
HTML_PATH = BASE_DIR / "index.html"
HOST = "127.0.0.1"
PORT = 8001

SEED_PROGRAMS = [
    ("B.Tech in Computer Science & Engineering", "Engineering", "4 Years", "Ring Road & Electronic City", 360, "Core algorithms, distributed systems, cloud & software engineering."),
    ("B.Tech in AI & Machine Learning", "Engineering", "4 Years", "Ring Road Campus", 180, "Deep learning, NLP, computer vision & applied data science."),
    ("B.Tech in Electronics & Communication", "Engineering", "4 Years", "Ring Road Campus", 180, "VLSI design, embedded systems, IoT & signal processing."),
    ("BBA (Hons.) Business Administration", "Management", "3 Years", "Ring Road Campus", 120, "Finance, marketing analytics, entrepreneurship & operations."),
    ("MBA (Master of Business Administration)", "Management", "2 Years", "Ring Road Campus", 120, "Strategic management, fintech, product leadership & case labs."),
    ("B.Des in Interaction & UX Design", "Design", "4 Years", "Ring Road Campus", 60, "Human-centered design, prototyping, visual systems & usability."),
    ("MCA (Master of Computer Applications)", "Computing", "2 Years", "Ring Road Campus", 90, "Full-stack engineering, databases, cybersecurity & cloud computing."),
]

SEED_NOTICES = [
    ("Admissions 2026–27 Open", "Admissions", "Applications for B.Tech, BBA, B.Des, MBA, and MCA programs are now open. Early counseling slots close soon.", "2026-12-01"),
    ("Aatmatrisha Annual Tech & Cultural Fest", "Campus", "Student clubs and project teams can submit innovation showcase entries at the Student Activity Center.", "2026-12-04"),
    ("End-Semester Examination Schedule", "Academics", "Final theory and lab examination timetables for all UG and PG semesters have been published.", "2026-12-05"),
    ("Spring Campus Placement Cohort", "Placements", "Pre-placement talks and technical workshops begin next Monday across Engineering and Management.", "2026-12-07"),
]


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS programs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                department TEXT NOT NULL,
                duration TEXT NOT NULL,
                campus TEXT NOT NULL,
                intake INTEGER NOT NULL,
                summary TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS notices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                tag TEXT NOT NULL,
                details TEXT NOT NULL,
                published_date TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS inquiries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT NOT NULL,
                program_name TEXT NOT NULL,
                message TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        if conn.execute("SELECT COUNT(*) FROM programs").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO programs (name, department, duration, campus, intake, summary) VALUES (?, ?, ?, ?, ?, ?)",
                SEED_PROGRAMS,
            )
        if conn.execute("SELECT COUNT(*) FROM notices").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO notices (title, tag, details, published_date) VALUES (?, ?, ?, ?)",
                SEED_NOTICES,
            )


class PESHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: dict | list, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def log_message(self, format: str, *args) -> None:
        print(f"[{self.address_string()}] {format % args}")

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            if not HTML_PATH.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "index.html not found")
                return
            html = HTML_PATH.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        if path == "/api/health":
            self._send_json({"status": "ok", "portal": "PES University"})
            return

        if path == "/api/dashboard":
            with get_conn() as conn:
                programs = [dict(r) for r in conn.execute("SELECT * FROM programs ORDER BY department, id")]
                notices = [dict(r) for r in conn.execute("SELECT * FROM notices ORDER BY id DESC")]
                inquiries = [dict(r) for r in conn.execute("SELECT * FROM inquiries ORDER BY id DESC LIMIT 10")]
            self._send_json({
                "university": "PES University",
                "programs": programs,
                "notices": notices,
                "inquiries": inquiries,
            })
            return

        if path == "/api/programs":
            query = parse_qs(parsed.query)
            dept = query.get("department", [None])[0]
            with get_conn() as conn:
                if dept and dept != "All":
                    rows = conn.execute("SELECT * FROM programs WHERE department = ? ORDER BY id", (dept,))
                else:
                    rows = conn.execute("SELECT * FROM programs ORDER BY department, id")
                self._send_json([dict(r) for r in rows])
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            data = self._read_json()
        except json.JSONDecodeError:
            self._send_json({"error": "Invalid JSON body"}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/inquiries":
            full_name = str(data.get("full_name", "")).strip()
            email = str(data.get("email", "")).strip()
            phone = str(data.get("phone", "")).strip()
            program_name = str(data.get("program_name", "")).strip()
            message = str(data.get("message", "")).strip()

            if not full_name or not email or not phone or not program_name:
                self._send_json(
                    {"error": "Name, email, phone, and preferred program are required."},
                    HTTPStatus.BAD_REQUEST,
                )
                return

            with get_conn() as conn:
                cur = conn.execute(
                    "INSERT INTO inquiries (full_name, email, phone, program_name, message) VALUES (?, ?, ?, ?, ?)",
                    (full_name, email, phone, program_name, message),
                )
                row = dict(conn.execute("SELECT * FROM inquiries WHERE id = ?", (cur.lastrowid,)).fetchone())
            self._send_json(row, HTTPStatus.CREATED)
            return

        if path == "/api/notices":
            title = str(data.get("title", "")).strip()
            tag = str(data.get("tag", "Campus")).strip()
            details = str(data.get("details", "")).strip()
            published_date = str(data.get("published_date", "2026-12-07")).strip()

            if not title or not details:
                self._send_json({"error": "Notice title and details are required."}, HTTPStatus.BAD_REQUEST)
                return

            with get_conn() as conn:
                cur = conn.execute(
                    "INSERT INTO notices (title, tag, details, published_date) VALUES (?, ?, ?, ?)",
                    (title, tag, details, published_date),
                )
                row = dict(conn.execute("SELECT * FROM notices WHERE id = ?", (cur.lastrowid,)).fetchone())
            self._send_json(row, HTTPStatus.CREATED)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        parts = parsed.path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "api" and parts[1] == "notices":
            notice_id = parts[2]
            with get_conn() as conn:
                cur = conn.execute("DELETE FROM notices WHERE id = ?", (notice_id,))
                if cur.rowcount == 0:
                    self._send_json({"error": "Notice not found"}, HTTPStatus.NOT_FOUND)
                    return
            self._send_json({"deleted": True, "id": int(notice_id)})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")


def run() -> None:
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), PESHandler)
    print(f"PES University portal running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down PES server...")
        server.server_close()


if __name__ == "__main__":
    run()
