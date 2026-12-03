"""
Seed script to populate realistic initial CodeSync workspace data in PostgreSQL.
Uses deterministic Supabase-compatible UUIDs; stores NO password hashes.
Idempotent: skips seeding if projects already exist.
"""
import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func

from app.db.database import AsyncSessionLocal, engine, Base
import app.models  # noqa: F401
from app.models.user import User, ProjectMember, MemberRole
from app.models.project import Project
from app.models.file import ProjectFile, FileSnapshot, compute_sha256, filename_from_path
from app.models.invitation import Invitation
from app.models.debug_session import DebugSession, DebugStatus
from app.models.revision import SourceRevisionEvent

APP_PY_REV24 = '''from flask import Flask, jsonify, request

app = Flask(__name__)
products = [
    {"id": 1, "name": "Laptop", "price": 55000},
    {"id": 2, "name": "Keyboard", "price": 1500}
]

@app.route("/api/products", methods=["GET"])
def get_products():
    return jsonify(products)
'''

APP_PY_REV25 = '''from flask import Flask, jsonify, request

app = Flask(__name__)
products = [
    {"id": 1, "name": "Laptop", "price": 55000},
    {"id": 2, "name": "Keyboard", "price": 1500}
]

@app.route("/api/products", methods=["GET"])
def get_products():
    result = [p for p in products if p["price"] > 1000]
    return jsonify(result)
'''

DEBUG_SCRIPT_REV24 = '''products = [
    {"id": 1, "name": "Laptop", "price": 55000},
    {"id": 2, "name": "Keyboard", "price": 1500},
]

def get_products():
    result = []
    for product in products:
        if product["price"] > 1000:
            result.append(product)
    return result

if __name__ == "__main__":
    items = get_products()
    print(f"Loaded {len(items)} catalog items")
'''

DEBUG_SCRIPT_REV25 = '''products = [
    {"id": 1, "name": "Laptop", "price": 55000},
    {"id": 2, "name": "Keyboard", "price": 1500},
]

def get_products():
    result = [p for p in products if p["price"] > 1000]
    return result

if __name__ == "__main__":
    items = get_products()
    print(f"Loaded {len(items)} filtered catalog items")
'''


async def seed() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        proj_count = await db.execute(select(func.count(Project.id)))
        if (proj_count.scalar() or 0) > 0:
            print("Database already seeded.")
            return

        now = datetime.now(timezone.utc)
        users_spec = [
            ("Varun Kumar", "varun@example.com", "varun", "Online", now),
            ("Alex Morgan", "alex@example.com", "alex_morgan", "Online", now),
            ("Sarah Wilson", "sarah@example.com", "sarah_wilson", "Online", now),
            ("David Lee", "david@example.com", "david_lee", "Away", now - timedelta(minutes=10)),
            ("Emma Johnson", "emma@example.com", "emma_johnson", "Offline", now - timedelta(days=1)),
            ("James Brown", "james@example.com", "james_brown", "Online", now),
        ]

        users_by_email: dict[str, User] = {}
        for full_name, email, uname, st, la in users_spec:
            res = await db.execute(select(User).where(User.email == email))
            u = res.scalar_one_or_none()
            if not u:
                u = User(
                    supabase_user_id=uuid.uuid5(uuid.NAMESPACE_DNS, f"codesync:{email}"),
                    full_name=full_name,
                    email=email,
                    username=uname,
                    status=st,
                    last_active=la,
                )
                db.add(u)
                await db.flush()
            users_by_email[email] = u

        varun = users_by_email["varun@example.com"]
        alex = users_by_email["alex@example.com"]
        sarah = users_by_email["sarah@example.com"]
        david = users_by_email["david@example.com"]
        emma = users_by_email["emma@example.com"]
        james = users_by_email["james@example.com"]

        p1 = Project(
            name="E-Commerce Platform",
            description="A collaborative e-commerce application with microservices, checkout pipeline, and catalog APIs.",
            icon="bag",
            owner_id=varun.id,
            visibility="private",
            programming_language="Python 3.13",
            template="Web Application",
            status="active",
            current_revision=25,
            updated_at=now - timedelta(minutes=10),
        )
        p2 = Project(
            name="Student Management System",
            description="Manage student records, attendance metrics, grading schemes, and academic reporting.",
            icon="graduation",
            owner_id=varun.id,
            visibility="shared",
            programming_language="JavaScript",
            template="Web Application",
            status="active",
            current_revision=14,
            updated_at=now - timedelta(hours=2),
        )
        p3 = Project(
            name="Portfolio Website",
            description="Personal portfolio and developer showcase with interactive graphics, technical blog, and live demos.",
            icon="monitor",
            owner_id=varun.id,
            visibility="private",
            programming_language="TypeScript",
            template="Web Application",
            status="active",
            current_revision=8,
            updated_at=now - timedelta(days=1),
        )
        p4 = Project(
            name="Data Analytics Dashboard",
            description="Interactive dashboard for exploring business data, customer retention funnel metrics, and cohorts.",
            icon="chart",
            owner_id=alex.id,
            visibility="shared",
            programming_language="Python",
            template="Python Application",
            status="archived",
            current_revision=19,
            updated_at=now - timedelta(days=3),
        )
        db.add_all([p1, p2, p3, p4])
        await db.flush()

        for pid, uid, role in [
            (p1.id, varun.id, MemberRole.OWNER),
            (p1.id, alex.id, MemberRole.OWNER),
            (p1.id, sarah.id, MemberRole.ADMIN),
            (p1.id, david.id, MemberRole.EDITOR),
            (p2.id, varun.id, MemberRole.OWNER),
            (p2.id, sarah.id, MemberRole.ADMIN),
            (p2.id, emma.id, MemberRole.EDITOR),
            (p2.id, james.id, MemberRole.VIEWER),
            (p3.id, varun.id, MemberRole.OWNER),
            (p3.id, sarah.id, MemberRole.EDITOR),
            (p4.id, alex.id, MemberRole.OWNER),
            (p4.id, varun.id, MemberRole.EDITOR),
            (p4.id, david.id, MemberRole.EDITOR),
            (p4.id, emma.id, MemberRole.VIEWER),
        ]:
            db.add(ProjectMember(project_id=pid, user_id=uid, role=role))

        f_main = ProjectFile(
            project_id=p1.id,
            name="main.py",
            path="src/main.py",
            language="python",
            content=DEBUG_SCRIPT_REV25,
            content_hash=compute_sha256(DEBUG_SCRIPT_REV25),
            revision=25,
            updated_by=alex.id,
            last_modified_by=alex.id,
        )
        f_app = ProjectFile(
            project_id=p1.id,
            name="app.py",
            path="src/app.py",
            language="python",
            content=APP_PY_REV25,
            content_hash=compute_sha256(APP_PY_REV25),
            revision=25,
            updated_by=alex.id,
            last_modified_by=alex.id,
        )
        f_routes = ProjectFile(
            project_id=p1.id,
            name="routes.py",
            path="src/routes.py",
            language="python",
            content='"""API route handlers."""\n\ndef register_routes(app):\n    pass\n',
            content_hash=compute_sha256('"""API route handlers."""\n\ndef register_routes(app):\n    pass\n'),
            revision=24,
            updated_by=sarah.id,
            last_modified_by=sarah.id,
        )
        f_models = ProjectFile(
            project_id=p1.id,
            name="models.py",
            path="src/models.py",
            language="python",
            content='"""Catalog & Order domain models."""\nfrom dataclasses import dataclass\n\n@dataclass\nclass Product:\n    id: int\n    name: str\n    price: int\n',
            content_hash=compute_sha256('"""Catalog & Order domain models."""\nfrom dataclasses import dataclass\n\n@dataclass\nclass Product:\n    id: int\n    name: str\n    price: int\n'),
            revision=23,
            updated_by=alex.id,
            last_modified_by=alex.id,
        )
        f_test = ProjectFile(
            project_id=p1.id,
            name="test_catalog.py",
            path="tests/test_catalog.py",
            language="python",
            content='def test_price_filter():\n    prices = [55000, 1500]\n    assert all(p > 1000 for p in prices)\n',
            content_hash=compute_sha256('def test_price_filter():\n    prices = [55000, 1500]\n    assert all(p > 1000 for p in prices)\n'),
            revision=22,
            updated_by=david.id,
            last_modified_by=david.id,
        )
        f_req = ProjectFile(
            project_id=p1.id,
            name="requirements.txt",
            path="requirements.txt",
            language="plaintext",
            content="flask==3.0.0\npytest==8.3.5\n",
            content_hash=compute_sha256("flask==3.0.0\npytest==8.3.5\n"),
            revision=10,
            updated_by=varun.id,
            last_modified_by=varun.id,
        )
        f_readme = ProjectFile(
            project_id=p1.id,
            name="README.md",
            path="README.md",
            language="markdown",
            content="# E-Commerce Platform\n\nCollaborative Python service with real-time CRDT editing and revision-aware debugging.\n",
            content_hash=compute_sha256("# E-Commerce Platform\n\nCollaborative Python service with real-time CRDT editing and revision-aware debugging.\n"),
            revision=10,
            updated_by=varun.id,
            last_modified_by=varun.id,
        )
        p1_files = [f_main, f_app, f_routes, f_models, f_test, f_req, f_readme]
        db.add_all(p1_files)

        extra_files = []
        for proj, path, lang, code in [
            (p2, "src/index.js", "javascript", "const students = [{ id: 1, name: 'Aarav', gpa: 3.9 }];\nconsole.log(students);\n"),
            (p3, "src/App.tsx", "typescript", "export function Portfolio() { return 'Varun Kumar — Systems Engineer'; }\n"),
            (p4, "src/pipeline.py", "python", "def summarize(values):\n    return sum(values) / max(len(values), 1)\nprint(summarize([10, 20, 30]))\n"),
        ]:
            ef = ProjectFile(
                project_id=proj.id,
                name=filename_from_path(path),
                path=path,
                language=lang,
                content=code,
                content_hash=compute_sha256(code),
                revision=proj.current_revision,
                updated_by=proj.owner_id,
                last_modified_by=proj.owner_id,
            )
            extra_files.append(ef)
            db.add(ef)
        await db.flush()

        for sf in [*p1_files, *extra_files]:
            db.add(
                FileSnapshot(
                    file_id=sf.id,
                    revision=sf.revision,
                    text_content=sf.content,
                    version_hash=sf.content_hash,
                )
            )

        db.add_all([
            SourceRevisionEvent(
                project_id=p1.id,
                file_id=f_models.id,
                revision=23,
                updated_by=alex.id,
                previous_content="",
                new_content=f_models.content,
                change_summary="Updated models.py",
                created_at=now - timedelta(hours=1),
            ),
            SourceRevisionEvent(
                project_id=p1.id,
                file_id=f_routes.id,
                revision=24,
                updated_by=sarah.id,
                previous_content="",
                new_content=f_routes.content,
                change_summary="Updated routes.py",
                created_at=now - timedelta(minutes=15),
            ),
            SourceRevisionEvent(
                project_id=p1.id,
                file_id=f_app.id,
                revision=25,
                updated_by=alex.id,
                previous_content=APP_PY_REV24,
                new_content=APP_PY_REV25,
                change_summary="Modified app.py",
                created_at=now - timedelta(minutes=2),
            ),
            SourceRevisionEvent(
                project_id=p1.id,
                file_id=f_main.id,
                revision=25,
                updated_by=alex.id,
                previous_content=DEBUG_SCRIPT_REV24,
                new_content=DEBUG_SCRIPT_REV25,
                change_summary="Modified main.py",
                created_at=now - timedelta(minutes=2),
            ),
        ])

        db.add(
            DebugSession(
                session_code="DS-024",
                project_id=p1.id,
                file_id=f_main.id,
                user_id=sarah.id,
                source_hash=compute_sha256(DEBUG_SCRIPT_REV24),
                source_revision=24,
                status=DebugStatus.PAUSED,
                process_id=4920,
                current_line=9,
                output="[10:42:01] [INFO] Debug session #DS-024 started by Sarah Wilson.\n[10:42:02] [INFO] Loaded source revision 24. Process attached (PID: 4920).\n[10:42:05] [DEBUG] Current function: get_products | File: src/main.py\n[10:42:05] [INFO] Breakpoint hit at src/main.py:9. Program execution paused.",
                variables_json=json.dumps({
                    "locals": {
                        "product": {"id": 1, "name": "Laptop", "price": 55000},
                        "result": [],
                    },
                    "globals": {
                        "products": "List (2 items)",
                    },
                }),
                call_stack_json=json.dumps([
                    {"function": "get_products", "file": "src/main.py", "line": 9},
                    {"function": "<module>", "file": "src/main.py", "line": 14},
                ]),
                breakpoints_json=json.dumps([9]),
                started_at=now - timedelta(minutes=18),
            )
        )

        db.add_all([
            Invitation(
                project_id=p1.id,
                email="michael@example.com",
                role=MemberRole.EDITOR,
                status="pending",
                invited_by=alex.id,
                created_at=now - timedelta(hours=2),
            ),
            Invitation(
                project_id=p2.id,
                email="priya@example.com",
                role=MemberRole.VIEWER,
                status="pending",
                invited_by=sarah.id,
                created_at=now - timedelta(days=1),
            ),
        ])

        await db.commit()
        print("Database seeded successfully.")


if __name__ == "__main__":
    asyncio.run(seed())
