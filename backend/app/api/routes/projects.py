"""
Project, Membership, and Workspace Team API routes.
"""
from datetime import datetime, timedelta, timezone
from uuid import UUID
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, func
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.api.deps import get_current_user, verify_project_access
from app.models.user import User, ProjectMember, MemberRole
from app.models.project import Project
from app.models.file import ProjectFile, FileSnapshot, compute_sha256, filename_from_path, parent_dir_from_path
from app.services.project_storage import cleanup_project_storage
from app.models.invitation import Invitation
from app.models.revision import SourceRevisionEvent
from app.models.workspace import ActivityEvent, ProjectRecentAccess
from app.services.collab_manager import collab_manager
from app.services.invitation_service import (
    apply_delivery_result,
    create_or_refresh_project_invitation,
    expire_if_needed,
    generate_invitation_token,
    send_invitation_email,
    build_invite_url,
    serialize_invitation,
)
from app.services.workspace_events import (
    compute_effective_status,
    create_notification,
    push_notification_ws,
    record_activity,
)
from app.schemas.project import (
    ProjectCreate,
    ProjectUpdate,
    ProjectResponse,
    CollaboratorBrief,
    OwnershipTransferRequest,
    ProjectMemberAdd,
    ProjectMemberUpdate,
    ProjectMemberResponse,
    ActivityEventResponse,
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


async def _serialize_project(
    project: Project,
    db: AsyncSession,
    current_user_id: UUID | None = None,
    last_accessed_at: datetime | None = None,
) -> ProjectResponse:
    owner_res = await db.execute(select(User).where(User.id == project.owner_id))
    owner = owner_res.scalar_one_or_none()
    owner_name = (owner.name or owner.username) if owner else None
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
        owner_name=owner_name,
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
        last_accessed_at=last_accessed_at,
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
    recent_res = await db.execute(
        select(ProjectRecentAccess).where(ProjectRecentAccess.user_id == current_user.id)
    )
    recent_map = {r.project_id: r.last_accessed_at for r in recent_res.scalars().all()}
    return [await _serialize_project(p, db, current_user.id, recent_map.get(p.id)) for p in projects]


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
            parent_dir=parent_dir_from_path(path),
            file_type="text",
            language=lang,
            content=content,
            content_hash=content_hash,
            file_size=len(content.encode("utf-8")),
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

    await record_activity(
        db,
        project_id=project.id,
        actor_user_id=current_user.id,
        event_type="project_created",
        description=f"created project {project.name}",
    )

    seen_invite_emails: set[str] = set()
    for raw_email in project_in.invite_emails:
        clean_email = raw_email.strip().lower()
        if not clean_email or clean_email in seen_invite_emails or clean_email == current_user.email.lower():
            continue
        seen_invite_emails.add(clean_email)
        inv, _, _ = await create_or_refresh_project_invitation(
            project=project,
            invited_email_raw=clean_email,
            assigned_role=MemberRole.EDITOR,
            invited_by_user=current_user,
            db=db,
            allow_existing_pending_refresh=False,
        )
        await record_activity(
            db,
            project_id=project.id,
            actor_user_id=current_user.id,
            event_type="member_invited",
            description=f"invited {inv.invited_email} as Editor",
        )

    await db.commit()
    await db.refresh(project)
    return await _serialize_project(project, db, current_user.id)


@router.get("/{project_id}/presence")
async def get_project_presence(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return real-time online collaborator presence for an authorized project member."""
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    pid = str(project_id)
    collaborators = list(collab_manager.project_presence.get(pid, {}).values())
    return {
        "project_id": pid,
        "online_count": len(collaborators),
        "collaborators": collaborators,
    }


@router.get("/{project_id}/activity", response_model=List[ActivityEventResponse])
async def get_project_activity(
    project_id: UUID,
    limit: int = Query(default=40, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return persistent collaboration activity timeline for an authorized project member."""
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    res = await db.execute(
        select(ActivityEvent)
        .options(
            selectinload(ActivityEvent.actor),
            selectinload(ActivityEvent.target_user),
            selectinload(ActivityEvent.project),
        )
        .where(ActivityEvent.project_id == project_id)
        .order_by(ActivityEvent.created_at.desc())
        .limit(limit)
    )
    events = res.scalars().all()
    return [
        ActivityEventResponse(
            id=ev.id,
            actor_user_id=ev.actor_user_id,
            actor_name=(ev.actor.name or ev.actor.username) if ev.actor else "System",
            project_id=ev.project_id,
            project_name=ev.project.name if ev.project else "Project",
            event_type=ev.event_type,
            target_user_id=ev.target_user_id,
            target_user_name=(ev.target_user.name or ev.target_user.username) if ev.target_user else None,
            description=ev.description,
            meta=ev.meta or {},
            created_at=ev.created_at,
        )
        for ev in events
    ]


@router.post("/{project_id}/open")
async def record_project_open(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Record per-user recent access timestamp when opening a project workspace."""
    project = await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    now = datetime.now(timezone.utc)
    rec = (
        await db.execute(
            select(ProjectRecentAccess).where(
                ProjectRecentAccess.user_id == current_user.id,
                ProjectRecentAccess.project_id == project_id,
            )
        )
    ).scalar_one_or_none()
    if rec:
        rec.last_accessed_at = now
    else:
        db.add(ProjectRecentAccess(user_id=current_user.id, project_id=project_id, last_accessed_at=now))

    cutoff = now - timedelta(minutes=5)
    recent_open_ev = (
        await db.execute(
            select(ActivityEvent.id).where(
                ActivityEvent.project_id == project_id,
                ActivityEvent.actor_user_id == current_user.id,
                ActivityEvent.event_type == "project_opened",
                ActivityEvent.created_at >= cutoff,
            )
        )
    ).scalar_one_or_none()
    if not recent_open_ev:
        await record_activity(
            db,
            project_id=project.id,
            actor_user_id=current_user.id,
            event_type="project_opened",
            description=f"opened {project.name}",
        )

    await db.commit()
    return {"project_id": str(project_id), "last_accessed_at": now.isoformat()}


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
    await record_activity(
        db,
        project_id=project.id,
        actor_user_id=current_user.id,
        event_type="project_updated",
        description=f"updated details for {project.name}",
    )
    await db.commit()
    await db.refresh(project)
    return await _serialize_project(project, db, current_user.id)


@router.get("/{project_id}/presence")
async def get_project_presence(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return real-time online collaborator presence for an authorized project member."""
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    pid = str(project_id)
    collaborators = list(collab_manager.project_presence.get(pid, {}).values())
    return {
        "project_id": pid,
        "online_count": len(collaborators),
        "collaborators": collaborators,
    }


@router.get("/{project_id}/activity", response_model=List[ActivityEventResponse])
async def get_project_activity(
    project_id: UUID,
    limit: int = Query(default=40, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return persistent collaboration activity timeline for an authorized project member."""
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    res = await db.execute(
        select(ActivityEvent)
        .options(
            selectinload(ActivityEvent.actor),
            selectinload(ActivityEvent.target_user),
            selectinload(ActivityEvent.project),
        )
        .where(ActivityEvent.project_id == project_id)
        .order_by(ActivityEvent.created_at.desc())
        .limit(limit)
    )
    events = res.scalars().all()
    return [
        ActivityEventResponse(
            id=ev.id,
            actor_user_id=ev.actor_user_id,
            actor_name=(ev.actor.name or ev.actor.username) if ev.actor else "System",
            project_id=ev.project_id,
            project_name=ev.project.name if ev.project else "Project",
            event_type=ev.event_type,
            target_user_id=ev.target_user_id,
            target_user_name=(ev.target_user.name or ev.target_user.username) if ev.target_user else None,
            description=ev.description,
            meta=ev.meta or {},
            created_at=ev.created_at,
        )
        for ev in events
    ]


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
    cleanup_project_storage(project_id)
    return None


@router.get("/{project_id}/members", response_model=List[ProjectMemberResponse])
async def list_project_members(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    result = await db.execute(
        select(ProjectMember)
        .options(selectinload(ProjectMember.user), selectinload(ProjectMember.inviter))
        .where(ProjectMember.project_id == project_id)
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
            invited_by=m.invited_by,
            invited_by_name=(m.inviter.name or m.inviter.username) if m.inviter else None,
            status=compute_effective_status(m.user),
            last_active=m.user.last_active,
            joined_at=m.joined_at,
        )
        for m in members
        if m.user
    ]


@router.get("/{project_id}/invitations", response_model=List[InvitationResponse])
async def list_project_invitations(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.ADMIN)
    owner_res = await db.execute(select(User).where(User.id == project.owner_id))
    owner = owner_res.scalar_one_or_none()
    owner_name = (owner.name or owner.username) if owner else None

    res = await db.execute(
        select(Invitation)
        .options(selectinload(Invitation.inviter))
        .where(Invitation.project_id == project_id)
        .order_by(Invitation.created_at.desc())
    )
    invs = res.scalars().all()
    changed = False
    for inv in invs:
        if expire_if_needed(inv):
            changed = True
    if changed:
        await db.commit()

    return [
        serialize_invitation(
            inv,
            project_name=project.name,
            owner_name=owner_name,
        )
        for inv in invs
    ]


@router.post("/{project_id}/invitations", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
async def invite_to_project(
    project_id: UUID,
    invite_in: InvitationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.ADMIN)
    owner_res = await db.execute(select(User).where(User.id == project.owner_id))
    owner = owner_res.scalar_one_or_none()
    inv, invite_url, delivery = await create_or_refresh_project_invitation(
        project=project,
        invited_email_raw=str(invite_in.email),
        assigned_role=invite_in.role,
        invited_by_user=current_user,
        db=db,
        assigned_project_ids=invite_in.assigned_project_ids,
    )
    await db.flush()
    target_user = (
        await db.execute(select(User).where(func.lower(User.email) == inv.invited_email.lower()))
    ).scalar_one_or_none()
    await record_activity(
        db,
        project_id=project.id,
        actor_user_id=current_user.id,
        target_user_id=target_user.id if target_user else None,
        event_type="member_invited",
        description=f"invited {inv.invited_email} as {inv.assigned_role.value.title()}",
        meta={"invited_email": inv.invited_email, "role": inv.assigned_role.value},
    )
    pending_notif = None
    if target_user:
        pending_notif = await create_notification(
            db,
            recipient_user_id=target_user.id,
            actor_user_id=current_user.id,
            project_id=project.id,
            invitation_id=inv.id,
            event_type="project_invitation_received",
            title="New Project Invitation",
            description=f"You have been invited to join {project.name} as {inv.assigned_role.value.title()}.",
            action_url=f"/invitations/{inv.id}",
            meta={"role": inv.assigned_role.value},
        )
    await db.commit()
    await db.refresh(inv)
    if pending_notif:
        await push_notification_ws(
            pending_notif,
            actor_name=current_user.name or current_user.username,
            project_name=project.name,
            invitation_status="pending",
        )
    return serialize_invitation(
        inv,
        project_name=project.name,
        owner_name=(owner.name or owner.username) if owner else None,
        invited_by_name=current_user.name or current_user.username,
        invite_url=invite_url,
        email_dispatched=delivery.dispatched,
    )


@router.post("/{project_id}/invitations/{invitation_id}/resend", response_model=InvitationResponse)
async def resend_project_invitation(
    project_id: UUID,
    invitation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.ADMIN)
    res = await db.execute(
        select(Invitation)
        .options(selectinload(Invitation.inviter))
        .where(Invitation.id == invitation_id, Invitation.project_id == project_id)
    )
    inv = res.scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    if inv.status == "accepted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invitation has already been accepted")

    from datetime import datetime, timedelta, timezone

    raw_token, token_hash = generate_invitation_token()
    inv.status = "pending"
    inv.invitation_token_hash = token_hash
    inv.expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    inv.invited_by = current_user.id
    invite_url = build_invite_url(raw_token)
    delivery = await send_invitation_email(
        inv.invited_email,
        project.name,
        current_user.name or current_user.username,
        inv.assigned_role.value,
        invite_url,
        invitation_id=inv.id,
        workspace_id=project.owner_id,
        project_id=project.id,
        raw_token=raw_token,
    )
    apply_delivery_result(inv, delivery)
    await db.commit()
    await db.refresh(inv)
    return serialize_invitation(
        inv,
        project_name=project.name,
        invited_by_name=current_user.name or current_user.username,
        invite_url=invite_url,
        email_dispatched=delivery.dispatched,
    )


@router.delete("/{project_id}/invitations/{invitation_id}", response_model=InvitationResponse)
async def revoke_project_invitation(
    project_id: UUID,
    invitation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.ADMIN)
    res = await db.execute(
        select(Invitation)
        .options(selectinload(Invitation.inviter))
        .where(Invitation.id == invitation_id, Invitation.project_id == project_id)
    )
    inv = res.scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    if inv.status == "accepted":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Accepted invitations cannot be revoked. Remove the project member instead.",
        )
    inv.status = "revoked"
    inv.invitation_token_hash = None
    await record_activity(
        db,
        project_id=project.id,
        actor_user_id=current_user.id,
        event_type="invitation_revoked",
        description=f"revoked pending invitation for {inv.invited_email}",
    )
    await db.commit()
    await db.refresh(inv)
    return serialize_invitation(inv, project_name=project.name)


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
    prev_role = member.role.value
    member.role = role_in.role
    target_name = member.user.name or member.user.username
    await record_activity(
        db,
        project_id=project.id,
        actor_user_id=current_user.id,
        target_user_id=member.user_id,
        event_type="member_role_changed",
        description=f"changed {target_name}'s role from {prev_role.title()} to {role_in.role.value.title()}",
        meta={"previous_role": prev_role, "new_role": role_in.role.value},
    )
    role_notif = None
    if member.user_id != current_user.id:
        role_notif = await create_notification(
            db,
            recipient_user_id=member.user_id,
            actor_user_id=current_user.id,
            project_id=project.id,
            event_type="role_changed",
            title="Project Role Updated",
            description=f"Your role on {project.name} was updated to {role_in.role.value.title()}.",
            action_url=f"/projects/{project.id}/ide",
            meta={"role": role_in.role.value},
        )
    await db.commit()
    await db.refresh(member)
    if role_notif:
        await push_notification_ws(
            role_notif,
            actor_name=current_user.name or current_user.username,
            project_name=project.name,
        )
    return ProjectMemberResponse(
        id=member.id,
        user_id=member.user_id,
        name=member.user.name or member.user.username,
        username=member.user.username,
        email=member.user.email,
        role=member.role,
        status=compute_effective_status(member.user),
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
    removed_uid = str(member.user_id)
    target_user = (await db.execute(select(User).where(User.id == member.user_id))).scalar_one_or_none()
    target_label = (target_user.name or target_user.username) if target_user else "Collaborator"
    await db.delete(member)
    await record_activity(
        db,
        project_id=project.id,
        actor_user_id=current_user.id,
        target_user_id=member.user_id,
        event_type="member_removed",
        description=f"removed {target_label} from {project.name}",
    )
    rm_notif = await create_notification(
        db,
        recipient_user_id=member.user_id,
        actor_user_id=current_user.id,
        project_id=project.id,
        event_type="member_removed",
        title="Project Access Removed",
        description=f"Your collaborator access to {project.name} was removed by {current_user.name or current_user.username}.",
        action_url="/dashboard",
    )
    await db.commit()
    await push_notification_ws(
        rm_notif,
        actor_name=current_user.name or current_user.username,
        project_name=project.name,
    )
    await collab_manager.kick_user_from_project(str(project_id), removed_uid)
    return None


@router.post("/{project_id}/transfer-ownership", response_model=ProjectResponse)
async def transfer_project_ownership(
    project_id: UUID,
    payload: OwnershipTransferRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await verify_project_access(project_id, current_user, db, MemberRole.OWNER)
    if project.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the project owner can transfer ownership.")
    if payload.new_owner_user_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You are already the project owner.")

    target_res = await db.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == payload.new_owner_user_id,
        )
    )
    target_member = target_res.scalar_one_or_none()
    if not target_member:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ownership can only be transferred to an accepted collaborator of this project.",
        )

    prev_res = await db.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == current_user.id,
        )
    )
    prev_member = prev_res.scalar_one_or_none()
    if prev_member:
        prev_member.role = MemberRole.ADMIN
    else:
        db.add(ProjectMember(project_id=project_id, user_id=current_user.id, role=MemberRole.ADMIN))

    target_member.role = MemberRole.OWNER
    project.owner_id = payload.new_owner_user_id
    target_user = (await db.execute(select(User).where(User.id == payload.new_owner_user_id))).scalar_one_or_none()
    target_name = (target_user.name or target_user.username) if target_user else "Collaborator"
    await record_activity(
        db,
        project_id=project.id,
        actor_user_id=current_user.id,
        target_user_id=payload.new_owner_user_id,
        event_type="ownership_transferred",
        description=f"transferred ownership of {project.name} to {target_name}",
    )
    xfer_notif = await create_notification(
        db,
        recipient_user_id=payload.new_owner_user_id,
        actor_user_id=current_user.id,
        project_id=project.id,
        event_type="ownership_transferred",
        title="Project Ownership Transferred",
        description=f"You are now the owner of {project.name}.",
        action_url=f"/projects/{project.id}/ide",
    )
    await db.commit()
    await push_notification_ws(
        xfer_notif,
        actor_name=current_user.name or current_user.username,
        project_name=project.name,
    )
    await db.refresh(project)
    return await _serialize_project(project, db, current_user.id)


@router.get("/{project_id}/presence")
async def get_project_presence(
    project_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return real-time online collaborator presence for an authorized project member."""
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    pid = str(project_id)
    collaborators = list(collab_manager.project_presence.get(pid, {}).values())
    return {
        "project_id": pid,
        "online_count": len(collaborators),
        "collaborators": collaborators,
    }


@router.get("/{project_id}/activity", response_model=List[ActivityEventResponse])
async def get_project_activity(
    project_id: UUID,
    limit: int = Query(default=40, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return persistent collaboration activity timeline for an authorized project member."""
    await verify_project_access(project_id, current_user, db, MemberRole.VIEWER)
    res = await db.execute(
        select(ActivityEvent)
        .options(
            selectinload(ActivityEvent.actor),
            selectinload(ActivityEvent.target_user),
            selectinload(ActivityEvent.project),
        )
        .where(ActivityEvent.project_id == project_id)
        .order_by(ActivityEvent.created_at.desc())
        .limit(limit)
    )
    events = res.scalars().all()
    return [
        ActivityEventResponse(
            id=ev.id,
            actor_user_id=ev.actor_user_id,
            actor_name=(ev.actor.name or ev.actor.username) if ev.actor else "System",
            project_id=ev.project_id,
            project_name=ev.project.name if ev.project else "Project",
            event_type=ev.event_type,
            target_user_id=ev.target_user_id,
            target_user_name=(ev.target_user.name or ev.target_user.username) if ev.target_user else None,
            description=ev.description,
            meta=ev.meta or {},
            created_at=ev.created_at,
        )
        for ev in events
    ]
