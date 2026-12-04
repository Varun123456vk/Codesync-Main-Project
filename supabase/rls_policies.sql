-- CodeSync Supabase Row Level Security (RLS) Policies
-- Apply in Supabase SQL Editor if migrating directly onto a Supabase PostgreSQL database.
-- Note: CodeSync's FastAPI backend performs secondary authorization and connects via the trusted DB role.

ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE project_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE project_invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE files ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;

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

DROP POLICY IF EXISTS codesync_invitations_access ON project_invitations;
CREATE POLICY codesync_invitations_access ON project_invitations
  FOR ALL
  USING (
    invited_by IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
    OR lower(invited_email) = lower(coalesce(auth.jwt() ->> 'email', ''))
    OR project_id IN (
      SELECT p.id FROM projects p
      JOIN users u ON u.id = p.owner_id
      WHERE u.supabase_user_id = auth.uid()
    )
  );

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

DROP POLICY IF EXISTS codesync_notifications_owner ON notifications;
CREATE POLICY codesync_notifications_owner ON notifications
  FOR ALL
  USING (
    recipient_user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
  );

ALTER TABLE email_integrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE email_oauth_states ENABLE ROW LEVEL SECURITY;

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

ALTER TABLE workspace_members ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS codesync_workspace_members_select ON workspace_members;
CREATE POLICY codesync_workspace_members_select ON workspace_members
  FOR SELECT
  USING (
    user_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
    OR workspace_id IN (SELECT id FROM users WHERE supabase_user_id = auth.uid())
  );
