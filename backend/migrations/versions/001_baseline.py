"""初始结构，兼容已有的无版本号数据库。"""
from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("""
CREATE TABLE IF NOT EXISTS app_user (
	id BIGSERIAL NOT NULL,
	email VARCHAR(255) NOT NULL,
	password_hash VARCHAR(255) NOT NULL,
	nickname VARCHAR(64),
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (email)
)
""")
    op.execute("""
CREATE TABLE IF NOT EXISTS deck (
	id BIGSERIAL NOT NULL,
	user_id BIGINT NOT NULL,
	name VARCHAR(100) NOT NULL,
	description TEXT,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_deck_user_name UNIQUE (user_id, name),
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE
)
""")
    op.execute("""
CREATE TABLE IF NOT EXISTS study_goal (
	user_id BIGINT NOT NULL,
	daily_goal INTEGER NOT NULL,
	PRIMARY KEY (user_id),
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE
)
""")
    op.execute("""
CREATE TABLE IF NOT EXISTS document (
	id BIGSERIAL NOT NULL,
	user_id BIGINT NOT NULL,
	deck_id BIGINT,
	filename VARCHAR(255) NOT NULL,
	file_hash VARCHAR(64) NOT NULL,
	file_path VARCHAR(512) NOT NULL,
	file_type VARCHAR(10) NOT NULL,
	mode VARCHAR(20) NOT NULL,
	focus TEXT,
	status VARCHAR(20) NOT NULL,
	char_count INTEGER NOT NULL,
	chunk_count INTEGER NOT NULL,
	card_count INTEGER NOT NULL,
	error_msg TEXT,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_document_user_hash UNIQUE (user_id, file_hash),
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE,
	FOREIGN KEY(deck_id) REFERENCES deck (id) ON DELETE SET NULL
)
""")
    op.execute("""
CREATE TABLE IF NOT EXISTS chunk (
	id BIGSERIAL NOT NULL,
	document_id BIGINT NOT NULL,
	idx INTEGER NOT NULL,
	content TEXT NOT NULL,
	char_start INTEGER NOT NULL,
	char_end INTEGER NOT NULL,
	is_table BOOLEAN NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_chunk_doc_idx UNIQUE (document_id, idx),
	FOREIGN KEY(document_id) REFERENCES document (id) ON DELETE CASCADE
)
""")
    op.execute("""
CREATE TABLE IF NOT EXISTS card (
	id BIGSERIAL NOT NULL,
	user_id BIGINT NOT NULL,
	document_id BIGINT NOT NULL,
	source_chunk_id BIGINT,
	kind VARCHAR(10) NOT NULL,
	question TEXT NOT NULL,
	answer TEXT NOT NULL,
	edited_by_user BOOLEAN NOT NULL,
	ease FLOAT NOT NULL,
	interval_days INTEGER NOT NULL,
	reps INTEGER NOT NULL,
	lapses INTEGER NOT NULL,
	next_review_at TIMESTAMP WITH TIME ZONE,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE,
	FOREIGN KEY(document_id) REFERENCES document (id) ON DELETE CASCADE,
	FOREIGN KEY(source_chunk_id) REFERENCES chunk (id) ON DELETE SET NULL
)
""")
    op.execute("""
CREATE TABLE IF NOT EXISTS reading_position (
	document_id BIGINT NOT NULL,
	chunk_id BIGINT NOT NULL,
	viewed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (document_id),
	FOREIGN KEY(document_id) REFERENCES document (id) ON DELETE CASCADE,
	FOREIGN KEY(chunk_id) REFERENCES chunk (id) ON DELETE CASCADE
)
""")
    op.execute("""
CREATE TABLE IF NOT EXISTS review_log (
	id BIGSERIAL NOT NULL,
	card_id BIGINT NOT NULL,
	rating SMALLINT NOT NULL,
	prev_interval INTEGER NOT NULL,
	new_interval INTEGER NOT NULL,
	reviewed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT ck_review_rating CHECK (rating >= 0 AND rating <= 5),
	FOREIGN KEY(card_id) REFERENCES card (id) ON DELETE CASCADE
)
""")
    op.execute("""
CREATE INDEX IF NOT EXISTS idx_card_review ON card (user_id, next_review_at)
""")


def downgrade():
    raise RuntimeError("初始版本保留既有数据表")
