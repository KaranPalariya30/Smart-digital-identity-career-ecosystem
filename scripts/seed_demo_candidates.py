#!/usr/bin/env python3
"""Create fictional, clearly labelled students for demonstrating the recruiter side.

    python scripts/seed_demo_candidates.py            # create or refresh (safe to repeat)
    python scripts/seed_demo_candidates.py --remove   # hide them all from recruiters

Run it while `python scripts/dev.py start` is up. It uses only the normal APIs,
so consent, verification and audit logging behave as they do for real users.
Run it again after a restart: the local chain resets, so credentials are reissued.
Local demos only.
"""
import argparse
import sys
import urllib.parse

from e2e_check import ADMIN, Http

PASSWORD = "Demo-Student@12345"

# name, email tag, year, availability, skills, projects, experience, verified skills, revoked?
CANDIDATES = [
    ("Aarav", 2027, "internship", "python,fastapi,sql,rest api,docker",
     ["Order tracking REST API in Python and FastAPI with SQL storage"],
     ["Backend intern: wrote Python REST APIs and SQL reports"], "python,fastapi,sql", False),
    ("Meera", 2027, "both", "python,fastapi,sql,rest api",
     ["Library REST API using FastAPI, Python and SQL"], [], "", False),
    ("Chirag", 2027, "internship", "java,spring boot,sql,rest api",
     ["Payroll service in Java and Spring Boot with SQL"], ["Intern: maintained Java REST APIs"],
     "java,sql", False),
    ("Divya", 2027, "internship", "python,machine learning,tensorflow,sql",
     ["Crop disease classifier with TensorFlow and Python, a machine learning project"], [],
     "python,machine learning", False),
    ("Eshan", 2028, "internship", "python,fastapi,docker",
     ["URL shortener with FastAPI and Docker in Python"], [], "python", False),
    ("Farah", 2027, "full_time", "python,sql,aws,docker",
     ["Sales dashboard pipeline in Python and SQL on AWS"], ["Data intern: Python and SQL"],
     "python,sql", True),   # credential is revoked, so it must not count
]


def login(h, email, password):
    return h.json("POST", "/api/auth/login", {"email": email, "password": password})[1].get("access_token")


def require(ok, what, detail):
    if not ok:
        sys.exit(f"FAILED: {what}: {detail}")


def student_token(h, name, email):
    token = login(h, email, PASSWORD)
    if token:
        return token
    code, reg = h.json("POST", "/api/auth/register", {"name": name, "email": email, "password": PASSWORD})
    require(code == 201 and reg.get("verification_token"), f"register {email} (is dev mode on?)", reg)
    h.json("POST", "/api/auth/verify-email", {"token": reg["verification_token"]})
    token = login(h, email, PASSWORD)
    require(token, f"log in {email}", "no token")
    return token


def ensure_credential(h, admin, student, name, skills, revoke):
    title = f"{name} Skills Certificate (demo)"
    mine = h.json("GET", "/api/blockchain/credentials/mine", token=student)[1]
    wanted = "REVOKED" if revoke else "VERIFIED"
    for item in mine if isinstance(mine, list) else []:
        if item["certificate_name"] == title:
            status = h.call("POST", f"/api/blockchain/credentials/{item['credential_id']}/verify")[1].get("status")
            if status == wanted:
                return
    user_id = h.json("GET", "/api/auth/me", token=student)[1]["id"]
    query = urllib.parse.urlencode({"user_id": user_id, "certificate_name": title, "skills": skills})
    # A new chain or an older record needs fresh bytes, so the hash is unique.
    content = f"%PDF-1.4 demo certificate {title} #{len(mine)}".encode()
    code, body = h.form("POST", f"/api/blockchain/credentials?{query}",
                        files={"file": ("demo.pdf", content)}, token=admin)
    require(code == 201, f"issue credential for {name}", body)
    if revoke:
        code, body = h.json("POST", f"/api/blockchain/credentials/{body['credential_id']}/revoke", token=admin)
        require(code == 200, f"revoke credential for {name}", body)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:5173")
    ap.add_argument("--remove", action="store_true")
    args = ap.parse_args()
    if urllib.parse.urlparse(args.base).hostname not in ("localhost", "127.0.0.1"):
        sys.exit("Refusing to create accounts with a published password on a non-local server.")
    h = Http(args.base)
    require(h.call("GET", "/svc/talent/health")[0] == 200, "talent service", "start the platform first")

    admin = None if args.remove else login(h, *ADMIN)
    require(args.remove or admin, "admin login", "demo admin account")
    for first, year, availability, skills, projects, experience, verified, revoke in CANDIDATES:
        name, email = f"{first} (demo data)", f"demo.{first.lower()}@example.com"
        if args.remove:
            token = login(h, email, PASSWORD)
            if token:
                h.json("DELETE", "/api/talent/visibility", token=token)
                print(f"hidden   {name}")
            continue
        token = student_token(h, name, email)
        if verified:
            ensure_credential(h, admin, token, name, verified, revoke)
        code, body = h.json("PUT", "/api/talent/visibility", {
            "consent": True, "graduation_year": year, "availability": availability,
            "skills": skills.split(","), "projects": projects, "experience": experience,
            "education": ["B.Tech Computer Science (fictional)"],
        }, token=token)
        require(code == 200, f"profile for {name}", body)
        print(f"ready    {name}")


if __name__ == "__main__":
    main()
