-- CodeSync Supabase Row Level Security (RLS) Policies
-- Apply in Supabase SQL Editor if migrating directly onto a Supabase PostgreSQL database.
-- Note: CodeSync's FastAPI backend performs secondary authorization and connects via the trusted DB role.

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE project_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE project_invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE files ENABLE ROW LEVEL SECURITY;
ALTER TABLE file_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE source_revision_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE yjs_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE activity_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE debug_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE project_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE project_recent_access ENABLE ROW LEVEL SECURITY;
ALTER TABLE email_integrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE email_oauth_states ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE github_connections ENABLE ROW LEVEL SECURITY;
ALTER TABLE github_repositories ENABLE ROW LEVEL SECURITY;

-- Users: authenticated users can read/update their own profile row
DROP POLICY IF EXISTS codesync_users_self ON users;
CREATE POLICY codesync_users_self ON users
  FOR ALL
  USING (supabase_user_id = auth.uid())
  WITH CHECK (supabase_user_id = auth.uid());

-- Projects: owners and active project members can read; only owners can mutate/delete
DROP POLICY IF EXISTS codesync_projects_select ON projects;
CREATE POLICY codesync_projects_select ON projects
  FOR SELECT
  USING (
    owner_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
    OR id IN (
      SELECT pm.project_id FROM project_members pm
      JOIN users u ON u.id = pm.user_id
      WHERE u.supabase_user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS codesync_projects_owner_write ON projects;
CREATE POLICY codesync_projects_owner_write ON projects
  FOR ALL
  USING (owner_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid()))
  WITH CHECK (owner_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid()));

-- Project Members: members & owners can view; only project owners/admins can manage
DROP POLICY IF EXISTS codesync_members_select ON project_members;
CREATE POLICY codesync_members_select ON project_members
  FOR SELECT
  USING (
    user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
    OR project_id IN (
      SELECT p.id FROM projects p
      JOIN users u ON u.id = p.owner_id
      WHERE u.supabase_user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS codesync_members_admin_write ON project_members;
CREATE POLICY codesync_members_admin_write ON project_members
  FOR ALL
  USING (
    project_id IN (
      SELECT p.id FROM projects p
      JOIN users u ON u.id = p.owner_id
      WHERE u.supabase_user_id = auth.uid()
    )
  )
  WITH CHECK (
    project_id IN (
      SELECT p.id FROM projects p
      JOIN users u ON u.id = p.owner_id
      WHERE u.supabase_user_id = auth.uid()
    )
  );

-- Project Invitations: invitees can read their own email's invite; only project owners/admins can create/revoke
DROP POLICY IF EXISTS codesync_invitations_select ON project_invitations;
CREATE POLICY codesync_invitations_select ON project_invitations
  FOR SELECT
  USING (
    invited_by IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
    OR lower(invited_email) = lower(coalesce(auth.jwt() ->> 'email', ''))
    OR project_id IN (
      SELECT p.id FROM projects p
      JOIN users u ON u.id = p.owner_id
      WHERE u.supabase_user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS codesync_invitations_owner_write ON project_invitations;
CREATE POLICY codesync_invitations_owner_write ON project_invitations
  FOR INSERT
  WITH CHECK (
    project_id IN (
      SELECT p.id FROM projects p
      JOIN users u ON u.id = p.owner_id
      WHERE u.supabase_user_id = auth.uid()
    )
    OR project_id IN (
      SELECT pm.project_id FROM project_members pm
      JOIN users u ON u.id = pm.user_id
      WHERE u.supabase_user_id = auth.uid() AND pm.role IN ('owner', 'admin')
    )
  );

DROP POLICY IF EXISTS codesync_invitations_owner_modify ON project_invitations;
CREATE POLICY codesync_invitations_owner_modify ON project_invitations
  FOR UPDATE
  USING (
    lower(invited_email) = lower(coalesce(auth.jwt() ->> 'email', ''))
    OR project_id IN (
      SELECT p.id FROM projects p
      JOIN users u ON u.id = p.owner_id
      WHERE u.supabase_user_id = auth.uid()
    )
  );

-- Files: all project members can read; only owner/admin/editor can create/update/delete (never viewer)
DROP POLICY IF EXISTS codesync_files_member_select ON files;
CREATE POLICY codesync_files_member_select ON files
  FOR SELECT
  USING (
    project_id IN (
      SELECT p.id FROM projects p
      JOIN users u ON u.id = p.owner_id
      WHERE u.supabase_user_id = auth.uid()
    )
    OR project_id IN (
      SELECT pm.project_id FROM project_members pm
      JOIN users u ON u.id = pm.user_id
      WHERE u.supabase_user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS codesync_files_editor_write ON files;
CREATE POLICY codesync_files_editor_write ON files
  FOR ALL
  USING (
    project_id IN (
      SELECT p.id FROM projects p
      JOIN users u ON u.id = p.owner_id
      WHERE u.supabase_user_id = auth.uid()
    )
    OR project_id IN (
      SELECT pm.project_id FROM project_members pm
      JOIN users u ON u.id = pm.user_id
      WHERE u.supabase_user_id = auth.uid() AND pm.role IN ('owner', 'admin', 'editor')
    )
  )
  WITH CHECK (
    project_id IN (
      SELECT p.id FROM projects p
      JOIN users u ON u.id = p.owner_id
      WHERE u.supabase_user_id = auth.uid()
    )
    OR project_id IN (
      SELECT pm.project_id FROM project_members pm
      JOIN users u ON u.id = pm.user_id
      WHERE u.supabase_user_id = auth.uid() AND pm.role IN ('owner', 'admin', 'editor')
    )
  );

-- File Snapshots, Revisions, Yjs Documents & Activity Events: project-member scoped
DROP POLICY IF EXISTS codesync_snapshots_member_select ON file_snapshots;
CREATE POLICY codesync_snapshots_member_select ON file_snapshots
  FOR SELECT
  USING (
    project_id IN (
      SELECT p.id FROM projects p JOIN users u ON u.id = p.owner_id WHERE u.supabase_user_id = auth.uid()
    )
    OR project_id IN (
      SELECT pm.project_id FROM project_members pm JOIN users u ON u.id = pm.user_id WHERE u.supabase_user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS codesync_revisions_member_select ON source_revision_events;
CREATE POLICY codesync_revisions_member_select ON source_revision_events
  FOR SELECT
  USING (
    project_id IN (
      SELECT p.id FROM projects p JOIN users u ON u.id = p.owner_id WHERE u.supabase_user_id = auth.uid()
    )
    OR project_id IN (
      SELECT pm.project_id FROM project_members pm JOIN users u ON u.id = pm.user_id WHERE u.supabase_user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS codesync_yjs_member_select ON yjs_documents;
CREATE POLICY codesync_yjs_member_select ON yjs_documents
  FOR SELECT
  USING (
    project_id IN (
      SELECT p.id FROM projects p JOIN users u ON u.id = p.owner_id WHERE u.supabase_user_id = auth.uid()
    )
    OR project_id IN (
      SELECT pm.project_id FROM project_members pm JOIN users u ON u.id = pm.user_id WHERE u.supabase_user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS codesync_activity_member_select ON activity_events;
CREATE POLICY codesync_activity_member_select ON activity_events
  FOR SELECT
  USING (
    project_id IN (
      SELECT p.id FROM projects p JOIN users u ON u.id = p.owner_id WHERE u.supabase_user_id = auth.uid()
    )
    OR project_id IN (
      SELECT pm.project_id FROM project_members pm JOIN users u ON u.id = pm.user_id WHERE u.supabase_user_id = auth.uid()
    )
  );

-- Debug Sessions & Execution Runs: project members can view session status; only owner of session controls/mutates
DROP POLICY IF EXISTS codesync_debug_sessions_member_select ON debug_sessions;
CREATE POLICY codesync_debug_sessions_member_select ON debug_sessions
  FOR SELECT
  USING (
    user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
    OR project_id IN (
      SELECT p.id FROM projects p JOIN users u ON u.id = p.owner_id WHERE u.supabase_user_id = auth.uid()
    )
    OR project_id IN (
      SELECT pm.project_id FROM project_members pm JOIN users u ON u.id = pm.user_id WHERE u.supabase_user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS codesync_debug_sessions_owner_write ON debug_sessions;
CREATE POLICY codesync_debug_sessions_owner_write ON debug_sessions
  FOR ALL
  USING (user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid()))
  WITH CHECK (user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid()));

DROP POLICY IF EXISTS codesync_project_runs_owner ON project_runs;
CREATE POLICY codesync_project_runs_owner ON project_runs
  FOR ALL
  USING (started_by IN (SELECT id FROM users WHERE supabase_user_id = auth.uid()))
  WITH CHECK (started_by IN (SELECT id FROM users WHERE supabase_user_id = auth.uid()));

DROP POLICY IF EXISTS codesync_recent_access_owner ON project_recent_access;
CREATE POLICY codesync_recent_access_owner ON project_recent_access
  FOR ALL
  USING (user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid()))
  WITH CHECK (user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid()));

-- Notifications: recipient-only
DROP POLICY IF EXISTS codesync_notifications_owner ON notifications;
CREATE POLICY codesync_notifications_owner ON notifications
  FOR ALL
  USING (
    recipient_user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
  )
  WITH CHECK (
    recipient_user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
  );

-- Email & GitHub OAuth Integrations: strictly owner-scoped
DROP POLICY IF EXISTS codesync_email_integrations_owner ON email_integrations;
CREATE POLICY codesync_email_integrations_owner ON email_integrations
  FOR ALL
  USING (supabase_user_id = auth.uid())
  WITH CHECK (supabase_user_id = auth.uid());

DROP POLICY IF EXISTS codesync_email_oauth_states_owner ON email_oauth_states;
CREATE POLICY codesync_email_oauth_states_owner ON email_oauth_states
  FOR ALL
  USING (supabase_user_id = auth.uid())
  WITH CHECK (supabase_user_id = auth.uid());

DROP POLICY IF EXISTS codesync_github_connections_owner ON github_connections;
CREATE POLICY codesync_github_connections_owner ON github_connections
  FOR ALL
  USING (user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid()))
  WITH CHECK (user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid()));

DROP POLICY IF EXISTS codesync_github_repositories_owner ON github_repositories;
CREATE POLICY codesync_github_repositories_owner ON github_repositories
  FOR ALL
  USING (user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid()))
  WITH CHECK (user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid()));

-- Workspace Members
DROP POLICY IF EXISTS codesync_workspace_members_select ON workspace_members;
CREATE POLICY codesync_workspace_members_select ON workspace_members
  FOR SELECT
  USING (
    user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
    OR workspace_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
  );
