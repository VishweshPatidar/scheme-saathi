-- Initial schema (docs/PLAN.md section 2). The backend owns every migration; rag-service only reads and
-- writes these tables. Never edit this file after it has run anywhere: add V2__... instead.

CREATE EXTENSION IF NOT EXISTS vector;

-- One row per verified scheme file (data/schemes/<id>.json), written by the rag-service loader.
CREATE TABLE scheme (
  id text PRIMARY KEY,                       -- 'pm-kisan'
  name_en text NOT NULL,
  name_hi text,
  aliases text[] NOT NULL DEFAULT '{}',      -- en + hi + hinglish names
  level text NOT NULL CHECK (level IN ('central', 'state')),
  state_code text,                           -- null for central
  categories text[] NOT NULL,
  target jsonb NOT NULL DEFAULT '{}',        -- coarse filter hints (gender, occupation...)
  source_urls text[] NOT NULL CHECK (cardinality(source_urls) > 0),
  last_verified date NOT NULL,
  raw jsonb NOT NULL,                        -- the whole verified file, including enrolment
  file_hash text NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);

-- Searchable text pieces of a scheme with their embeddings.
-- vector(768) assumes a 768-dimension embedding model; confirmed in S3.2, changed only by a new migration.
CREATE TABLE scheme_chunk (
  id bigserial PRIMARY KEY,
  scheme_id text NOT NULL REFERENCES scheme (id) ON DELETE CASCADE,
  section text NOT NULL,                     -- overview|eligibility|exclusions|benefits|documents|how_to_apply|faq_n
  lang text NOT NULL DEFAULT 'en',
  content text NOT NULL,
  content_hash text NOT NULL,
  embedding vector(768) NOT NULL,
  embedding_model text NOT NULL,
  UNIQUE (scheme_id, section, lang)
);
-- No ANN index at ~150 rows (an exact scan is faster); add HNSW when there are more than ~5k rows.

-- Minimum data per user: Telegram id, language, consent time.
CREATE TABLE app_user (
  user_id bigint PRIMARY KEY,                -- Telegram user id (= private chat id)
  lang text NOT NULL DEFAULT 'hi',
  consent_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz
);

-- Optional coarse bands only; never exact income, name or phone.
CREATE TABLE user_profile (
  user_id bigint PRIMARY KEY REFERENCES app_user ON DELETE CASCADE,
  state_code text,
  age_band text,
  gender text,
  occupation text,
  income_band text,
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE chat_session (
  user_id bigint PRIMARY KEY REFERENCES app_user ON DELETE CASCADE,
  wizard_step text,                          -- null = free chat
  turns jsonb NOT NULL DEFAULT '[]',         -- last 3 Q/A pairs
  expires_at timestamptz NOT NULL
);

-- No foreign key to app_user on purpose: logs use an HMAC user_ref, never the raw Telegram id.
CREATE TABLE query_log (
  request_id uuid PRIMARY KEY,
  user_ref text NOT NULL,                    -- HMAC-SHA256(user_id, LOG_HMAC_SECRET)
  created_at timestamptz NOT NULL DEFAULT now(),
  lang text,
  question text NOT NULL,
  profile jsonb,
  status text NOT NULL,
  answer text,
  retrieved jsonb,
  sources jsonb,
  grounding_warnings jsonb,
  model jsonb,
  usage jsonb,
  timings_ms jsonb,
  error text,
  feedback smallint                          -- +1 / -1 from /feedback (Phase 6)
);
CREATE INDEX ON query_log (user_ref, created_at);
CREATE INDEX ON query_log (created_at);
