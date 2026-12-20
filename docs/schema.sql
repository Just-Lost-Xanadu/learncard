-- learncard 数据库结构（PostgreSQL 16）
-- 8 张表：app_user / deck / document / chunk / card / review_log / reading_position / study_goal

BEGIN;

-- ---------------------------------------------------------------- 用户
CREATE TABLE app_user (
    id            BIGSERIAL PRIMARY KEY,
    email         VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    nickname      VARCHAR(64),
    guest_expires_at TIMESTAMPTZ,
    deepseek_key  TEXT,  -- 密文
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ix_app_user_guest_expires_at ON app_user(guest_expires_at);

-- ---------------------------------------------------------------- 卡片集（分组）
CREATE TABLE deck (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    name        VARCHAR(100) NOT NULL,
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, name)
);

-- ---------------------------------------------------------------- 资料
CREATE TABLE document (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    deck_id     BIGINT REFERENCES deck(id) ON DELETE SET NULL,
    filename    VARCHAR(255) NOT NULL,
    file_hash   CHAR(64) NOT NULL,                    -- sha256，用于重复上传检测
    file_path   VARCHAR(512) NOT NULL,
    file_type   VARCHAR(10) NOT NULL,                 -- docx / pdf / md / txt
    key_version VARCHAR(64),
    mode        VARCHAR(20) NOT NULL DEFAULT 'exam',  -- exam/defense/understand/glossary/template/import/extract
    attempt     INTEGER NOT NULL DEFAULT 1,
    preview     BOOLEAN NOT NULL DEFAULT FALSE,
    card_limit  INTEGER,
    focus       TEXT,                                 -- 用户补充要求
    status      VARCHAR(20) NOT NULL DEFAULT 'pending',
                -- pending / parsing / generating / done / failed / cancelled
    char_count  INT NOT NULL DEFAULT 0,
    chunk_count INT NOT NULL DEFAULT 0,
    card_count  INT NOT NULL DEFAULT 0,
    error_msg   TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, file_hash)
);

-- ---------------------------------------------------------------- 分块（溯源基座）
CREATE TABLE chunk (
    id          BIGSERIAL PRIMARY KEY,
    document_id BIGINT NOT NULL REFERENCES document(id) ON DELETE CASCADE,
    idx         INT NOT NULL,
    content     TEXT NOT NULL,
    char_start  INT NOT NULL,        -- 在文档纯文本中的起始字符位置
    char_end    INT NOT NULL,
    is_table    BOOLEAN NOT NULL DEFAULT FALSE,  -- 表格行，默认不参与出卡
    UNIQUE (document_id, idx)
);

-- ---------------------------------------------------------------- 卡片
CREATE TABLE card (
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    document_id     BIGINT NOT NULL REFERENCES document(id) ON DELETE CASCADE,
    source_chunk_id BIGINT REFERENCES chunk(id) ON DELETE SET NULL,
    kind            VARCHAR(10) NOT NULL DEFAULT 'qa',   -- qa 问答卡 | outline 结构条目
    question        TEXT NOT NULL,
    answer          TEXT NOT NULL,
    favorite        BOOLEAN NOT NULL DEFAULT FALSE,
    paused          BOOLEAN NOT NULL DEFAULT FALSE,
    edited_by_user  BOOLEAN NOT NULL DEFAULT FALSE,
    -- SRS 状态（SM-2 简化版）
    ease            REAL NOT NULL DEFAULT 2.5,
    interval_days   INT NOT NULL DEFAULT 0,
    reps            INT NOT NULL DEFAULT 0,
    lapses          INT NOT NULL DEFAULT 0,
    next_review_at  TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------- 复习记录
CREATE TABLE review_log (
    id            BIGSERIAL PRIMARY KEY,
    card_id       BIGINT NOT NULL REFERENCES card(id) ON DELETE CASCADE,
    rating        SMALLINT NOT NULL CHECK (rating BETWEEN 0 AND 5),
    prev_interval INT NOT NULL,
    new_interval  INT NOT NULL,
    reviewed_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------- 索引
CREATE TABLE reading_position (
    document_id BIGINT PRIMARY KEY REFERENCES document(id) ON DELETE CASCADE,
    chunk_id BIGINT NOT NULL REFERENCES chunk(id) ON DELETE CASCADE,
    viewed_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE study_goal (
    user_id BIGINT PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
    daily_goal INTEGER NOT NULL
);

CREATE INDEX idx_card_review  ON card (user_id, next_review_at) WHERE kind = 'qa';
CREATE INDEX idx_card_doc     ON card (document_id);
CREATE INDEX idx_chunk_doc    ON chunk (document_id, idx);
CREATE INDEX idx_document_user ON document (user_id, created_at DESC);
CREATE INDEX idx_review_card  ON review_log (card_id, reviewed_at DESC);

COMMIT;
