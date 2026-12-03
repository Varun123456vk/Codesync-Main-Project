"""
Project, Membership, and Workspace Team API routes.
"""
from uuid import UUID
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, func
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.api.deps import get_current_user, verify_project_access
from app.models.user import User, ProjectMember, MemberRole
from app.models.project import Project
from app.models.file import ProjectFile, FileSnapshot, compute_sha256, filename_from_path
from app.models.invitation import Invitation
from app.models.revision import SourceRevisionEvent
from app.schemas.project import (
    ProjectCreate,
    ProjectUpdate,
    ProjectResponse,
    CollaboratorBrief,
    ProjectMemberAdd,
    ProjectMemberUpdate,
    ProjectMemberResponse,
    InvitationCreate,
    InvitationResponse,
)

router = APIRouter(prefix="/projects", tags=["Projects"])


def _initials(name: str) -> str:
    parts = [p for p in name.strip().split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return (name[:2] if name else "US").upper()


def _template_files(project_name: str, language: str, template: str) -> list[tuple[str, str, str]]:
    """Generate initial starter files for a newly created project."""
    lang_lower = language.lower()
    if lang_lower == "python":
        if template == "Web Application":
            return [
                (
                    "src/app.py",
                    "python",
                    "from flask import Flask, jsonify\n\napp = Flask(__name__)\n\nproducts = [\n    {\"id\": 1, \"name\": \"Laptop\", \"price\": 55000},\n    {\"id\": 2, \"name\": \"Keyboard\", \"price\": 1500},\n]\n\n@app.route(\"/api/products\")\ndef get_products():\n    return jsonify(products)\n\nif __name__ == \"__main__\":\n    app.run(debug=True)\n",
                ),
                (
                    "src/main.py",
                    "python",
                    f"# {project_name} entry point\n\ndef greet(name: str) -> str:\n    return f\"Welcome to {{name}}\"\n\nif __name__ == \"__main__\":\n    print(greet(\"{project_name}\"))\n",
                ),
                ("requirements.txt", "plaintext", "flask==3.0.0\npytest==8.3.5\n"),
                ("README.md", "markdown", f"# {project_name}\n\nCreated with CodeSync ({template}).\n"),
            ]
        return [
            (
                "src/main.py",
                "python",
                f"# {project_name}\n\ndef compute_total(items: list[dict]) -> int:\n    total = 0\n    for item in items:\n        total += item[\"price\"]\n    return total\n\nif __name__ == \"__main__\":\n    sample = [{{\"name\": \"Node\", \"price\": 120}}, {{\"name\": \"Sync\", \"price\": 80}}]\n    print(f\"Total: {{compute_total(sample)}}\")\n",
            ),
            ("README.md", "markdown", f"# {project_name}\n\nLanguage: {language}\nTemplate: {template}\n"),
        ]
    ext_map = {
        "javascript": ("src/index.js", "javascript", f"console.log('Hello from {project_name}');\n"),
        "typescript": ("src/index.ts", "typescript", f"export const projectName: string = '{project_name}';\nconsole.log(projectName);\n"),
        "java": ("src/Main.java", "java", f"public class Main {{\n    public static void main(String[] args) {{\n        System.out.println(\"Hello from {project_name}\");\n    }}\n}}\n"),
        "c++": ("src/main.cpp", "cpp", f"#include <iostream>\nint main() {{\n    std::cout << \"Hello from {project_name}\" << std::endl;\n    return 0;\n}}\n"),
        "go": ("main.go", "go", f"package main\nimport \"fmt\"\nfunc main() {{\n    fmt.Println(\"Hello from {project_name}\")\n}}\n"),
    }
    path, monaco_lang, code = ext_map.get(lang_lower, ("src/main.txt", "plaintext", f"# {project_name}\n"))
    return [
        (path, monaco_lang, code),
        ("README.md", "markdown", f"# {project_name}\n\nLanguage: {language}\nTemplate: {template}\n"),
    ]


async def _serialize_project(project: Project, db: AsyncSession, current_user_id: UUID | None = None) -> ProjectResponse:
    owner_res = await db.execute(select(User).where(User.id == project.owner_id))
    owner = owner_res.scalar_one_or_none()
    collaborators: list[CollaboratorBrief] = []
    user_role: MemberRole | None = MemberRole.OWNER if current_user_id == project.owner_id else None
    if owner:
        collaborators.append(
            CollaboratorBrief(
                user_id=owner.id,
                name=owner.name or owner.username,
                initials=_initials(owner.name or owner.username),
                role="owner",
            )
        )
    mem_res = await db.execute(
        select(ProjectMember).options(selectinload(ProjectMember.user)).where(ProjectMember.project_id == project.id)
    )
    for m in mem_res.scalars().all():
        if current_user_id and m.user_id == current_user_id and user_role is None:
            user_role = m.role
        if m.user and m.user_id != project.owner_id:
            collaborators.append(
                CollaboratorBrief(
                    user_id=m.user.id,
                    name=m.user.name or m.user.username,
                    initials=_initials(m.user.name or m.user.username),
                    role=m.role.value,
                )
            )
    files_res = await db.execute(select(ProjectFile.id).where(ProjectFile.project_id == project.id))
    file_count = len(files_res.all())
    return ProjectResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        icon=project.icon,
        owner_id=project.owner_id,
        owner_supabase_user_id=owner.supabase_user_id if owner else None,
        visibility=project.visibility,
        programming_language=project.programming_language,
        template=project.template,
        status=project.status,
        current_revision=project.current_revision,
        source_type=project.source_type or "manual",
        github_repository_id=project.github_repository_id,
        github_full_name=project.github_full_name,
        imported_commit_sha=project.imported_commit_sha,
        user_role=user_role,
        collaborators=collaborators,
        file_count=file_count,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


@router.get("", response_model=List[ProjectResponse])
async def list_projects(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all projects owned by or shared with the authenticated user."""
    member_subq = select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)
    result = await db.execute(
        select(Project)
        .where(or_(Project.owner_id == current_user.id, Project.id.in_(member_subq)))
        .order_by(Project.updated_at.desc())
    )
    projects = result.scalars().all()
    return [await _serialize_project(p, db, current_user.id) for p in projects]


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    project_in: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new project, initialize starter files, and send any initial collaborator invitations."""
    dup = await db.execute(
        select(Project).where(Project.owner_id == current_user.id, Project.name == project_in.name.strip())
    )
    if dup.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A project with this name already exists in your workspace.",
        )

    project = Project(
        name=project_in.name.strip(),
        description=project_in.description,
        icon=project_in.icon,
        owner_id=current_user.id,
        visibility=project_in.visibility,
        programming_language=project_in.programming_language,
        template=project_in.template,
        status="active",
        current_revision=1,
    )
    db.add(project)
    await db.flush()

    owner_member = ProjectMember(
        project_id=project.id,
        user_id=current_user.id,
        role=MemberRole.OWNER,
    )
    db.add(owner_member)

    for path, lang, content in _template_files(project.name, project.programming_language, project.template):
        content_hash = compute_sha256(content)
        pf = ProjectFile(
            project_id=project.id,
            name=filename_from_path(path),
            path=path,
            language=lang,
            content=content,
            content_hash=content_hash,
            revision=1,
            updated_by=current_user.id,
            last_modified_by=current_user.id,
        )
        db.add(pf)
        await db.flush()
        db.add(
            FileSnapshot(
                file_id=pf.id,
                revision=1,
                text_content=content,
                version_hash=content_hash,
            )
        )
        db.add(
            SourceRevisionEvent(
                project_id=project.id,
                file_id=pf.id,
                revision=1,
                updated_by=current_user.id,
                previous_content="",
                new_content=content,
                change_summary=f"Initialized {path}",
            )
        )

    seen_invite_emails: set[str] = set()
    added_member_ids: set[UUID] = {current_user.id}
    for raw_email in project_in.invite_emails:
        clean_email = raw_email.strip().lower()
        if not clean_email or clean_email in seen_invite_emails or clean_email == current_user.email.lower():
            continue
        seen_invite_emails.add(clean_email)
        user_res = await db.execute(select(User).where(func.lower(User.email) == clean_email))
        invited_user = user_res.scalar_one_or_none()
        if invited_user and invited_user.id not in added_member_ids:
            db.add(ProjectMember(project_id=project.id, user_id=invited_user.id, role=MemberRole.EDITOR))
            added_member_ids.add(invited_user.id)
        db.add(
            Invitation(
                project_id=project.id,
                email=clean_email,
                role=MemberRole.EDITOR,
                status="accepted" if invited_user else "pending",
                invited_by=current_user.id,
            )
        )

    await db.commit()
    await db.refresh(project)
    return await _serialize_project(project, db, current_user.id)


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    return await _serialize_project(project, db, current_user.id)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: UUID,
    project_in: ProjectUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.ADMIN)
    for field in ("name", "description", "icon", "visibility", "programming_language", "status"):
        val = getattr(project_in, field)
        if val is not None:
            setattr(project, field, val)
    await db.commit()
    await db.refresh(project)
    return await _serialize_project(project, db, current_user.id)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.OWNER)
    if project.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the project owner can delete this project")
    await db.delete(project)
    await db.commit()
    return None


@router.get("/{project_id}/members", response_model=List[ProjectMemberResponse])
async def list_project_members(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    result = await db.execute(
        select(ProjectMember).options(selectinload(ProjectMember.user)).where(ProjectMember.project_id == project_id)
    )
    members = result.scalars().all()
    return [
        ProjectMemberResponse(
            id=m.id,
            user_id=m.user_id,
            name=m.user.name or m.user.username,
            username=m.user.username,
            email=m.user.email,
            role=m.role,
            status=m.user.status,
            last_active=m.user.last_active,
            joined_at=m.joined_at,
        )
        for m in members
        if m.user
    ]


@router.post("/{project_id}/invitations", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
async def invite_to_project(
    project_id: UUID,
    invite_in: InvitationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.ADMIN)
    if invite_in.role == MemberRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project ownership cannot be assigned via invitation.",
        )
    clean_email = invite_in.email.strip().lower()
    user_res = await db.execute(select(User).where(func.lower(User.email) == clean_email))
    invited_user = user_res.scalar_one_or_none()
    if invited_user:
        if invited_user.id == project.owner_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User is already the project owner.",
            )
        existing_mem = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == invited_user.id,
            )
        )
        if not existing_mem.scalar_one_or_none():
            db.add(ProjectMember(project_id=project_id, user_id=invited_user.id, role=invite_in.role))
        project.visibility = "shared"

    inv = Invitation(
        project_id=project_id,
        email=clean_email,
        role=invite_in.role,
        status="accepted" if invited_user else "pending",
        invited_by=current_user.id,
    )
    db.add(inv)
    await db.commit()
    await db.refresh(inv)
    return InvitationResponse(
        id=inv.id,
        project_id=inv.project_id,
        project_name=project.name,
        email=inv.email,
        role=inv.role,
        status=inv.status,
        invited_by=inv.invited_by,
        invited_by_name=current_user.name or current_user.username,
        created_at=inv.created_at,
        expires_at=inv.expires_at,
    )


@router.patch("/{project_id}/members/{member_id}", response_model=ProjectMemberResponse)
async def update_member_role(
    project_id: UUID,
    member_id: UUID,
    role_in: ProjectMemberUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.ADMIN)
    res = await db.execute(
        select(ProjectMember)
        .options(selectinload(ProjectMember.user))
        .where(
            ProjectMember.project_id == project_id,
            or_(ProjectMember.id == member_id, ProjectMember.user_id == member_id),
        )
    )
    member = res.scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    if member.user_id == project.owner_id and role_in.role != MemberRole.OWNER:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot downgrade project owner")
    if role_in.role == MemberRole.OWNER and member.user_id != project.owner_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot promote another member to owner")
    if (member.role == MemberRole.ADMIN or role_in.role == MemberRole.ADMIN) and project.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only project owner can manage admin roles")
    member.role = role_in.role
    await db.commit()
    await db.refresh(member)
    return ProjectMemberResponse(
        id=member.id,
        user_id=member.user_id,
        name=member.user.name or member.user.username,
        username=member.user.username,
        email=member.user.email,
        role=member.role,
        status=member.user.status,
        last_active=member.user.last_active,
        joined_at=member.joined_at,
    )


@router.delete("/{project_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    project_id: UUID,
    member_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.ADMIN)
    res = await db.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            or_(ProjectMember.id == member_id, ProjectMember.user_id == member_id),
        )
    )
    member = res.scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    if member.user_id == project.owner_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot remove project owner")
    if member.role == MemberRole.ADMIN and project.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only project owner can remove an admin")
    await db.delete(member)
    await db.commit()
    return None
