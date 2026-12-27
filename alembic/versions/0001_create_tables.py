"""create tables"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('departments',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('name', sa.String(length=150), nullable=False),
    sa.Column('short_name', sa.String(length=20), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_departments')),
    sa.UniqueConstraint('name', name='uq_departments_name'),
    sa.UniqueConstraint('short_name', name='uq_departments_short_name')
    )
    op.create_table('menus',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('slug', sa.String(length=100), nullable=False),
    sa.Column('path', sa.String(length=255), nullable=False),
    sa.Column('icon', sa.String(length=50), nullable=True),
    sa.Column('sort_order', sa.Integer(), server_default='0', nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_menus')),
    sa.UniqueConstraint('slug', name='uq_menus_slug')
    )
    op.create_table('popular_questions',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('question', sa.String(length=255), nullable=False),
    sa.Column('sort_order', sa.Integer(), server_default='0', nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_popular_questions')),
    sa.UniqueConstraint('question', name='uq_popular_questions_question')
    )
    op.create_table('resource_categories',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('sort_order', sa.Integer(), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_resource_categories')),
    sa.UniqueConstraint('name', name='uq_resource_categories_name')
    )
    op.create_table('skills',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_skills')),
    sa.UniqueConstraint('name', name='uq_skills_name')
    )
    op.create_table('social_links',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('platform', sa.String(length=50), nullable=False),
    sa.Column('url', sa.String(length=500), nullable=False),
    sa.Column('sort_order', sa.Integer(), server_default='0', nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_social_links')),
    sa.UniqueConstraint('platform', name='uq_social_links_platform')
    )
    op.create_table('learning_resources',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('category_id', sa.BigInteger(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('url', sa.String(length=1000), nullable=False),
    sa.Column('source_name', sa.String(length=100), nullable=True),
    sa.Column('is_featured', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('is_free', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['category_id'], ['resource_categories.id'], name='fk_learning_resources_category', ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_learning_resources'))
    )
    op.create_table('role_menus',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('role', sa.String(length=20), nullable=False),
    sa.Column('menu_id', sa.BigInteger(), nullable=False),
    sa.CheckConstraint("role IN ('student', 'admin')", name='ck_role_menus_role'),
    sa.ForeignKeyConstraint(['menu_id'], ['menus.id'], name='fk_role_menus_menu', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_role_menus')),
    sa.UniqueConstraint('role', 'menu_id', name='uq_role_menus_role_menu')
    )
    op.create_table('users',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('full_name', sa.String(length=100), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('phone', sa.String(length=20), nullable=True),
    sa.Column('photo_url', sa.String(length=500), nullable=True),
    sa.Column('department_id', sa.BigInteger(), nullable=True),
    sa.Column('role', sa.String(length=20), server_default='student', nullable=False),
    sa.Column('status', sa.String(length=20), server_default='active', nullable=False),
    sa.Column('is_email_verified', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('failed_login_count', sa.SmallInteger(), server_default='0', nullable=False),
    sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('password_changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint(r"email = lower(email) AND email ~ '^[^@[\:space\:]]+@seu[.]edu[.]bd$'", name='ck_users_email'),
    sa.CheckConstraint("role IN ('student', 'admin')", name='ck_users_role'),
    sa.CheckConstraint("status IN ('active', 'inactive')", name='ck_users_status'),
    sa.ForeignKeyConstraint(['department_id'], ['departments.id'], name='fk_users_department', ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name='uq_users_email')
    )
    op.create_table('activities',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('type', sa.String(length=30), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('reference_id', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_activities_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_activities'))
    )
    op.create_index('idx_activities_user_time', 'activities', ['user_id', sa.literal_column('created_at DESC')], unique=False)
    op.create_table('career_analyses',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('academic_level', sa.String(length=50), nullable=False),
    sa.Column('interests', sa.ARRAY(sa.Text()), server_default='{}', nullable=False),
    sa.Column('favorite_subjects', sa.ARRAY(sa.Text()), server_default='{}', nullable=False),
    sa.Column('skills', sa.ARRAY(sa.Text()), server_default='{}', nullable=False),
    sa.Column('career_goal', sa.String(length=255), nullable=True),
    sa.Column('total_score', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('analysis', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('total_score BETWEEN 0 AND 100', name='ck_career_analyses_score'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_career_analyses_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_career_analyses'))
    )
    op.create_index('idx_career_user_time', 'career_analyses', ['user_id', sa.literal_column('created_at DESC')], unique=False)
    op.create_table('chat_sessions',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_chat_sessions_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_chat_sessions'))
    )
    op.create_index('idx_chats_user_time', 'chat_sessions', ['user_id', sa.literal_column('updated_at DESC')], unique=False)
    op.create_table('interview_sessions',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('target_role', sa.String(length=100), nullable=False),
    sa.Column('total_score', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('feedback', sa.Text(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('total_score BETWEEN 0 AND 100', name='ck_interview_sessions_score'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_interview_sessions_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_interview_sessions'))
    )
    op.create_index('idx_interviews_user_time', 'interview_sessions', ['user_id', sa.literal_column('started_at DESC')], unique=False)
    op.create_table('jobs',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('title', sa.String(length=150), nullable=False),
    sa.Column('company', sa.String(length=150), nullable=False),
    sa.Column('type', sa.String(length=20), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('apply_url', sa.String(length=1000), nullable=False),
    sa.Column('deadline', sa.Date(), nullable=False),
    sa.Column('created_by', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("type IN ('job', 'internship')", name='ck_jobs_type'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name='fk_jobs_created_by', ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_jobs'))
    )
    op.create_table('otp_codes',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('code_hash', sa.String(length=255), nullable=False),
    sa.Column('purpose', sa.String(length=30), nullable=False),
    sa.Column('attempt_count', sa.SmallInteger(), server_default='0', nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("purpose IN ('email_verification', 'password_reset')", name='ck_otp_codes_purpose'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_otp_codes_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_otp_codes'))
    )
    op.create_index('idx_otp_user_purpose', 'otp_codes', ['user_id', 'purpose', sa.literal_column('created_at DESC')], unique=False)
    op.create_table('rating_points',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('source_type', sa.String(length=30), nullable=False),
    sa.Column('source_id', sa.BigInteger(), nullable=False),
    sa.Column('points', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("source_type IN ('task', 'mock_interview', 'resume')", name='ck_rating_points_source_type'),
    sa.CheckConstraint('points > 0', name='ck_rating_points_points'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_rating_points_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rating_points')),
    sa.UniqueConstraint('user_id', 'source_type', 'source_id', name='uq_rating_points_user_source')
    )
    op.create_table('resumes',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('title', sa.String(length=150), nullable=False),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('content', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    sa.Column('file_url', sa.String(length=500), nullable=True),
    sa.Column('is_completed', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("source IN ('built', 'uploaded')", name='ck_resumes_source'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_resumes_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_resumes'))
    )
    op.create_index('idx_resumes_user_time', 'resumes', ['user_id', sa.literal_column('updated_at DESC')], unique=False)
    op.create_table('student_profiles',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('current_year', sa.SmallInteger(), nullable=True),
    sa.Column('current_semester', sa.SmallInteger(), nullable=True),
    sa.Column('interests', sa.ARRAY(sa.Text()), server_default='{}', nullable=False),
    sa.Column('career_goal', sa.String(length=255), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('current_semester >= 1', name='ck_student_profiles_semester'),
    sa.CheckConstraint('current_year >= 1', name='ck_student_profiles_year'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_student_profiles_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_student_profiles')),
    sa.UniqueConstraint('user_id', name='uq_student_profiles_user')
    )
    op.create_table('student_semesters',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('semester_no', sa.SmallInteger(), nullable=False),
    sa.Column('name', sa.String(length=50), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('semester_no >= 1', name='ck_student_semesters_no'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_student_semesters_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_student_semesters')),
    sa.UniqueConstraint('user_id', 'semester_no', name='uq_student_semesters_user_no')
    )
    op.create_table('student_skills',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('skill_id', sa.BigInteger(), nullable=False),
    sa.Column('level', sa.String(length=20), server_default='beginner', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("level IN ('beginner', 'intermediate', 'advanced')", name='ck_student_skills_level'),
    sa.ForeignKeyConstraint(['skill_id'], ['skills.id'], name='fk_student_skills_skill', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_student_skills_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_student_skills')),
    sa.UniqueConstraint('user_id', 'skill_id', name='uq_student_skills_user_skill')
    )
    op.create_table('token_blacklist',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('jti', sa.Uuid(), nullable=False),
    sa.Column('token_type', sa.String(length=10), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("token_type IN ('access', 'refresh')", name='ck_token_blacklist_type'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_token_blacklist_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_token_blacklist')),
    sa.UniqueConstraint('jti', name='uq_token_blacklist_jti')
    )
    op.create_table('user_menus',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('menu_id', sa.BigInteger(), nullable=False),
    sa.Column('is_allowed', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['menu_id'], ['menus.id'], name='fk_user_menus_menu', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_user_menus_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_user_menus')),
    sa.UniqueConstraint('user_id', 'menu_id', name='uq_user_menus_user_menu')
    )
    op.create_table('user_settings',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('dark_mode', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('language', sa.String(length=5), server_default='en', nullable=False),
    sa.Column('email_notification', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("language IN ('en', 'bn')", name='ck_user_settings_language'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_user_settings_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_user_settings')),
    sa.UniqueConstraint('user_id', name='uq_user_settings_user')
    )
    op.create_table('career_recommendations',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('analysis_id', sa.BigInteger(), nullable=False),
    sa.Column('career_name', sa.String(length=100), nullable=False),
    sa.Column('rank', sa.SmallInteger(), nullable=False),
    sa.CheckConstraint('rank >= 1', name='ck_career_recommendations_rank'),
    sa.ForeignKeyConstraint(['analysis_id'], ['career_analyses.id'], name='fk_career_recommendations_analysis', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_career_recommendations')),
    sa.UniqueConstraint('analysis_id', 'rank', name='uq_career_recommendations_analysis_rank')
    )
    op.create_table('chat_messages',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('session_id', sa.BigInteger(), nullable=False),
    sa.Column('sender', sa.String(length=10), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("sender IN ('user', 'ai')", name='ck_chat_messages_sender'),
    sa.ForeignKeyConstraint(['session_id'], ['chat_sessions.id'], name='fk_chat_messages_session', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_chat_messages'))
    )
    op.create_index('idx_messages_session', 'chat_messages', ['session_id', 'id'], unique=False)
    op.create_table('interview_answers',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('session_id', sa.BigInteger(), nullable=False),
    sa.Column('question_no', sa.SmallInteger(), nullable=False),
    sa.Column('question', sa.Text(), nullable=False),
    sa.Column('answer', sa.Text(), nullable=True),
    sa.Column('score', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('feedback', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('question_no >= 1', name='ck_interview_answers_no'),
    sa.CheckConstraint('score BETWEEN 0 AND 100', name='ck_interview_answers_score'),
    sa.ForeignKeyConstraint(['session_id'], ['interview_sessions.id'], name='fk_interview_answers_session', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_interview_answers')),
    sa.UniqueConstraint('session_id', 'question_no', name='uq_interview_answers_session_no')
    )
    op.create_table('resume_scores',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('resume_id', sa.BigInteger(), nullable=False),
    sa.Column('score', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('feedback', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('score BETWEEN 0 AND 100', name='ck_resume_scores_score'),
    sa.ForeignKeyConstraint(['resume_id'], ['resumes.id'], name='fk_resume_scores_resume', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_resume_scores'))
    )
    op.create_index('idx_scores_resume_time', 'resume_scores', ['resume_id', sa.literal_column('created_at DESC')], unique=False)
    op.create_table('student_courses',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('semester_id', sa.BigInteger(), nullable=False),
    sa.Column('course_code', sa.String(length=20), nullable=False),
    sa.Column('course_name', sa.String(length=150), nullable=False),
    sa.Column('credit', sa.Numeric(precision=3, scale=1), nullable=False),
    sa.Column('marks', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('grade_point', sa.Numeric(precision=3, scale=2), nullable=True),
    sa.Column('attendance', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('is_completed', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('attendance BETWEEN 0 AND 100', name='ck_student_courses_attendance'),
    sa.CheckConstraint('credit >= 0', name='ck_student_courses_credit'),
    sa.CheckConstraint('grade_point BETWEEN 0 AND 4', name='ck_student_courses_grade'),
    sa.CheckConstraint('marks BETWEEN 0 AND 100', name='ck_student_courses_marks'),
    sa.ForeignKeyConstraint(['semester_id'], ['student_semesters.id'], name='fk_student_courses_semester', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_student_courses')),
    sa.UniqueConstraint('semester_id', 'course_code', name='uq_student_courses_semester_code')
    )
    op.create_table('study_plans',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('type', sa.String(length=20), nullable=False),
    sa.Column('course_id', sa.BigInteger(), nullable=True),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("type IN ('study', 'improvement')", name='ck_study_plans_type'),
    sa.ForeignKeyConstraint(['course_id'], ['student_courses.id'], name='fk_study_plans_course', ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_study_plans_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_study_plans'))
    )
    op.create_index('idx_plans_user_type_time', 'study_plans', ['user_id', 'type', sa.literal_column('created_at DESC')], unique=False)
    op.create_table('tasks',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('study_plan_id', sa.BigInteger(), nullable=True),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('category', sa.String(length=20), nullable=False),
    sa.Column('due_date', sa.Date(), nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("category IN ('study', 'job')", name='ck_tasks_category'),
    sa.ForeignKeyConstraint(['study_plan_id'], ['study_plans.id'], name='fk_tasks_study_plan', ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_tasks_user', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_tasks'))
    )
    op.create_index('idx_tasks_user_category', 'tasks', ['user_id', 'category'], unique=False)


def downgrade() -> None:
    op.drop_index('idx_tasks_user_category', table_name='tasks')
    op.drop_table('tasks')
    op.drop_index('idx_plans_user_type_time', table_name='study_plans')
    op.drop_table('study_plans')
    op.drop_table('student_courses')
    op.drop_index('idx_scores_resume_time', table_name='resume_scores')
    op.drop_table('resume_scores')
    op.drop_table('interview_answers')
    op.drop_index('idx_messages_session', table_name='chat_messages')
    op.drop_table('chat_messages')
    op.drop_table('career_recommendations')
    op.drop_table('user_settings')
    op.drop_table('user_menus')
    op.drop_table('token_blacklist')
    op.drop_table('student_skills')
    op.drop_table('student_semesters')
    op.drop_table('student_profiles')
    op.drop_index('idx_resumes_user_time', table_name='resumes')
    op.drop_table('resumes')
    op.drop_table('rating_points')
    op.drop_index('idx_otp_user_purpose', table_name='otp_codes')
    op.drop_table('otp_codes')
    op.drop_table('jobs')
    op.drop_index('idx_interviews_user_time', table_name='interview_sessions')
    op.drop_table('interview_sessions')
    op.drop_index('idx_chats_user_time', table_name='chat_sessions')
    op.drop_table('chat_sessions')
    op.drop_index('idx_career_user_time', table_name='career_analyses')
    op.drop_table('career_analyses')
    op.drop_index('idx_activities_user_time', table_name='activities')
    op.drop_table('activities')
    op.drop_table('users')
    op.drop_table('role_menus')
    op.drop_table('learning_resources')
    op.drop_table('social_links')
    op.drop_table('skills')
    op.drop_table('resource_categories')
    op.drop_table('popular_questions')
    op.drop_table('menus')
    op.drop_table('departments')
