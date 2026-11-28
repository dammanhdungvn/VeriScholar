"""Database schema initialization and idempotent DDL migration upgrades."""

import api.db.models as _models  # noqa: F401
import structlog
from api.db.models.base import Base
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

logger = structlog.get_logger("api.db.init")


async def ensure_database_schema(conn: AsyncConnection) -> None:
    """Ensure all 21 tables, columns, constraints, triggers, and vector/GIN indexes exist."""
    dialect_name = conn.dialect.name
    if dialect_name == "postgresql":
        # 1. Enable pgvector extension (fail-fast if extension is missing)
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))

        # 2. Create all 19 tables registered on Base.metadata idempotently
        await conn.run_sync(Base.metadata.create_all)

        # 3. Trigger functions for OCC and source detachment
        await conn.execute(
            text("""
                CREATE OR REPLACE FUNCTION handle_occ_and_timestamp()
                RETURNS TRIGGER AS $$
                BEGIN
                    NEW.updated_at = NOW();
                    NEW.version = OLD.version + 1;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;
            """)
        )

        await conn.execute(
            text("""
                CREATE OR REPLACE FUNCTION update_updated_at_column()
                RETURNS TRIGGER AS $$
                BEGIN
                    NEW.updated_at = NOW();
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;
            """)
        )

        await conn.execute(
            text("""
                CREATE OR REPLACE FUNCTION handle_note_source_detached()
                RETURNS TRIGGER AS $$
                BEGIN
                    IF OLD.document_id IS NOT NULL AND NEW.document_id IS NULL THEN
                        NEW.is_source_detached = TRUE;
                    END IF;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;
            """)
        )

        await conn.execute(
            text("""
                CREATE OR REPLACE FUNCTION document_chunks_tsv_update()
                RETURNS TRIGGER AS $$
                BEGIN
                    NEW.content_tsv :=
                        to_tsvector('english', COALESCE(NEW.content, '')) ||
                        to_tsvector('simple', COALESCE(NEW.content, ''));
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;
            """)
        )

        # 4. Idempotent schema DDL upgrades, triggers, and vector/GIN indexes
        await conn.execute(
            text("""
                DO $$
                BEGIN
                    -- folders table upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'folders'
                    ) THEN
                        ALTER TABLE folders 
                        ADD COLUMN IF NOT EXISTS color VARCHAR(30) DEFAULT '#6366f1' NOT NULL,
                        ADD COLUMN IF NOT EXISTS description TEXT NULL;
                    END IF;

                    -- drafts table upgrades & OCC trigger
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'drafts'
                    ) THEN
                        ALTER TABLE drafts
                        ADD COLUMN IF NOT EXISTS bib_content TEXT DEFAULT '' NOT NULL,
                        ADD COLUMN IF NOT EXISTS version INTEGER DEFAULT 1 NOT NULL,
                        ADD COLUMN IF NOT EXISTS previous_snapshot JSONB NULL,
                        ADD COLUMN IF NOT EXISTS pdf_preview_storage_path VARCHAR(500) NULL;

                        IF EXISTS (
                            SELECT 1 FROM information_schema.columns
                            WHERE table_name = 'drafts' AND column_name = 'template'
                        ) THEN
                            ALTER TABLE drafts ALTER COLUMN template DROP NOT NULL;
                            ALTER TABLE drafts ALTER COLUMN template SET DEFAULT 'standard';
                        END IF;

                        IF NOT EXISTS (
                            SELECT 1 FROM pg_trigger WHERE tgname = 'trg_drafts_occ'
                        ) THEN
                            CREATE TRIGGER trg_drafts_occ
                            BEFORE UPDATE ON drafts
                            FOR EACH ROW EXECUTE FUNCTION handle_occ_and_timestamp();
                        END IF;
                    END IF;

                    -- users table upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'users'
                    ) THEN
                        ALTER TABLE users 
                        ADD COLUMN IF NOT EXISTS role VARCHAR(30) DEFAULT 'researcher' NOT NULL,
                        ADD COLUMN IF NOT EXISTS institution VARCHAR(255) NULL,
                        ADD COLUMN IF NOT EXISTS academic_rank VARCHAR(100) NULL,
                        ADD COLUMN IF NOT EXISTS orcid_id VARCHAR(50) NULL,
                        ADD COLUMN IF NOT EXISTS avatar_url VARCHAR(500) NULL,
                        ADD COLUMN IF NOT EXISTS is_verified BOOLEAN DEFAULT FALSE NOT NULL,
                        ADD COLUMN IF NOT EXISTS department VARCHAR(255) NULL,
                        ADD COLUMN IF NOT EXISTS bio VARCHAR(1000) NULL,
                        ADD COLUMN IF NOT EXISTS research_interests VARCHAR(500) NULL,
                        ADD COLUMN IF NOT EXISTS google_scholar_url VARCHAR(500) NULL,
                        ADD COLUMN IF NOT EXISTS theme_preference VARCHAR(20)
                            DEFAULT 'system' NOT NULL,
                        ADD COLUMN IF NOT EXISTS byok_api_key_encrypted TEXT NULL;
                    END IF;

                    -- documents upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'documents'
                    ) THEN
                        ALTER TABLE documents
                        ADD COLUMN IF NOT EXISTS is_starred BOOLEAN DEFAULT FALSE NOT NULL,
                        ADD COLUMN IF NOT EXISTS starred_at TIMESTAMP WITH TIME ZONE NULL,
                        ADD COLUMN IF NOT EXISTS access_status VARCHAR(30)
                            DEFAULT 'open_access_pdf' NOT NULL;
                    END IF;

                    -- document_chunks upgrades (user_id, content_tsv, embedding vector(1536))
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables
                        WHERE table_name = 'document_chunks'
                    ) THEN
                        ALTER TABLE document_chunks
                        ADD COLUMN IF NOT EXISTS user_id UUID
                            REFERENCES users(id) ON DELETE CASCADE,
                        ADD COLUMN IF NOT EXISTS content_tsv TSVECTOR NULL;

                        IF EXISTS (
                            SELECT 1 FROM information_schema.columns
                            WHERE table_name = 'document_chunks'
                              AND column_name = 'embedding'
                              AND udt_name != 'vector'
                        ) THEN
                            ALTER TABLE document_chunks DROP COLUMN embedding;
                            ALTER TABLE document_chunks ADD COLUMN embedding vector(1536) NULL;
                        END IF;

                        IF NOT EXISTS (
                            SELECT 1 FROM pg_trigger
                            WHERE tgname = 'trg_document_chunks_tsv_update'
                        ) THEN
                            CREATE TRIGGER trg_document_chunks_tsv_update
                            BEFORE INSERT OR UPDATE OF content ON document_chunks
                            FOR EACH ROW EXECUTE FUNCTION document_chunks_tsv_update();
                        END IF;
                    END IF;

                    -- document_summaries & reference_items multi-tenant user_id upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables
                        WHERE table_name = 'document_summaries'
                    ) THEN
                        ALTER TABLE document_summaries
                        ADD COLUMN IF NOT EXISTS user_id UUID
                            REFERENCES users(id) ON DELETE CASCADE;
                    END IF;

                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables
                        WHERE table_name = 'reference_items'
                    ) THEN
                        ALTER TABLE reference_items
                        ADD COLUMN IF NOT EXISTS user_id UUID
                            REFERENCES users(id) ON DELETE CASCADE,
                        ADD COLUMN IF NOT EXISTS open_access_pdf_url VARCHAR(2048) NULL,
                        ADD COLUMN IF NOT EXISTS landing_url VARCHAR(2048) NULL,
                        ADD COLUMN IF NOT EXISTS access_status VARCHAR(32)
                            NOT NULL DEFAULT 'unverified',
                        ADD COLUMN IF NOT EXISTS resolution_sources JSONB NULL,
                        ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMP WITH TIME ZONE NULL;
                    END IF;

                    -- research_sessions upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'research_sessions'
                    ) THEN
                        ALTER TABLE research_sessions 
                        ADD COLUMN IF NOT EXISTS active_document_id UUID 
                            REFERENCES documents(id) ON DELETE SET NULL,
                        ADD COLUMN IF NOT EXISTS viewport_state JSONB 
                            DEFAULT '{"page": 1, "zoom_ratio": 1.0, "scroll_top": 0.0}'::jsonb 
                            NOT NULL,
                        ADD COLUMN IF NOT EXISTS active_tab VARCHAR(30) 
                            DEFAULT 'chat' NOT NULL,
                        ADD COLUMN IF NOT EXISTS is_archived BOOLEAN 
                            DEFAULT FALSE NOT NULL,
                        ADD COLUMN IF NOT EXISTS archived_at TIMESTAMP WITH TIME ZONE NULL,
                        ADD COLUMN IF NOT EXISTS workspace_type VARCHAR(20)
                            DEFAULT 'reading' NOT NULL,
                        ADD COLUMN IF NOT EXISTS draft_id UUID
                            REFERENCES drafts(id) ON DELETE CASCADE,
                        ADD COLUMN IF NOT EXISTS folder_id UUID
                            REFERENCES folders(id) ON DELETE SET NULL,
                        ADD COLUMN IF NOT EXISTS memory_summary TEXT NULL,
                        ADD COLUMN IF NOT EXISTS memory_summary_turn_count INTEGER
                            DEFAULT 0 NOT NULL;

                        ALTER TABLE research_sessions
                            DROP CONSTRAINT IF EXISTS ck_research_sessions_workspace_type;
                        ALTER TABLE research_sessions
                            ADD CONSTRAINT ck_research_sessions_workspace_type
                            CHECK (workspace_type IN ('reading', 'writing', 'graph', 'notes'));

                        CREATE INDEX IF NOT EXISTS idx_sessions_user_archived 
                        ON research_sessions (user_id, is_archived, updated_at);

                        CREATE INDEX IF NOT EXISTS idx_sessions_user_workspace_archived
                        ON research_sessions (user_id, workspace_type, is_archived, updated_at);
                    END IF;

                    -- draft_messages upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'draft_messages'
                    ) THEN
                        ALTER TABLE draft_messages
                        ADD COLUMN IF NOT EXISTS thread_id UUID
                            REFERENCES research_sessions(id) ON DELETE CASCADE,
                        ADD COLUMN IF NOT EXISTS reasoning_trace TEXT NULL,
                        ADD COLUMN IF NOT EXISTS source_attributions JSONB NULL,
                        ADD COLUMN IF NOT EXISTS timeline_events JSONB NULL,
                        ADD COLUMN IF NOT EXISTS thought_duration_seconds DOUBLE PRECISION NULL,
                        ADD COLUMN IF NOT EXISTS worked_seconds DOUBLE PRECISION NULL,
                        ADD COLUMN IF NOT EXISTS quotes_metadata JSONB NULL,
                        ADD COLUMN IF NOT EXISTS attachments_metadata JSONB NULL,
                        ADD COLUMN IF NOT EXISTS follow_up_suggestions JSONB NULL;

                        CREATE INDEX IF NOT EXISTS idx_draft_messages_thread_time
                        ON draft_messages (thread_id, created_at);
                    END IF;

                    -- graph_messages upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'graph_messages'
                    ) THEN
                        ALTER TABLE graph_messages
                        ADD COLUMN IF NOT EXISTS thread_id UUID
                            REFERENCES research_sessions(id) ON DELETE CASCADE,
                        ADD COLUMN IF NOT EXISTS folder_id UUID
                            REFERENCES folders(id) ON DELETE SET NULL,
                        ADD COLUMN IF NOT EXISTS role VARCHAR(20) DEFAULT 'user' NOT NULL,
                        ADD COLUMN IF NOT EXISTS content TEXT DEFAULT '' NOT NULL,
                        ADD COLUMN IF NOT EXISTS reasoning_trace TEXT NULL,
                        ADD COLUMN IF NOT EXISTS tool_calls JSONB NULL,
                        ADD COLUMN IF NOT EXISTS spotlight_data JSONB NULL,
                        ADD COLUMN IF NOT EXISTS arxiv_candidates JSONB NULL,
                        ADD COLUMN IF NOT EXISTS source_attributions JSONB NULL,
                        ADD COLUMN IF NOT EXISTS timeline_events JSONB NULL,
                        ADD COLUMN IF NOT EXISTS thought_duration_seconds DOUBLE PRECISION NULL,
                        ADD COLUMN IF NOT EXISTS worked_seconds DOUBLE PRECISION NULL,
                        ADD COLUMN IF NOT EXISTS trace_id VARCHAR(64) NULL,
                        ADD COLUMN IF NOT EXISTS quotes_metadata JSONB NULL,
                        ADD COLUMN IF NOT EXISTS attachments_metadata JSONB NULL,
                        ADD COLUMN IF NOT EXISTS follow_up_suggestions JSONB NULL;

                        IF NOT EXISTS (
                            SELECT 1 FROM pg_constraint
                            WHERE conname = 'ck_graph_messages_role'
                        ) THEN
                            ALTER TABLE graph_messages
                            ADD CONSTRAINT ck_graph_messages_role
                            CHECK (role IN ('user', 'assistant', 'tool'));
                        END IF;

                        CREATE INDEX IF NOT EXISTS idx_graph_messages_thread_time
                        ON graph_messages (thread_id, created_at);
                    END IF;

                    -- session_documents upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'session_documents'
                    ) THEN
                        ALTER TABLE session_documents
                        ADD COLUMN IF NOT EXISTS display_order INTEGER DEFAULT 0 NOT NULL;

                        CREATE INDEX IF NOT EXISTS idx_session_docs_document 
                        ON session_documents (document_id);
                    END IF;

                    -- session_threads upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables
                        WHERE table_name = 'session_threads'
                    ) THEN
                        ALTER TABLE session_threads
                        ADD COLUMN IF NOT EXISTS memory_summary TEXT NULL,
                        ADD COLUMN IF NOT EXISTS memory_summary_turn_count INTEGER
                            DEFAULT 0 NOT NULL;
                    END IF;

                    -- session_turns upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'session_turns'
                    ) THEN
                        ALTER TABLE session_turns
                        ADD COLUMN IF NOT EXISTS thread_id UUID NULL
                            REFERENCES session_threads(id) ON DELETE CASCADE,
                        ADD COLUMN IF NOT EXISTS trace_id VARCHAR(64) NULL,
                        ADD COLUMN IF NOT EXISTS quotes_metadata JSONB NULL,
                        ADD COLUMN IF NOT EXISTS attachments_metadata JSONB NULL,
                        ADD COLUMN IF NOT EXISTS follow_up_suggestions JSONB NULL;

                        CREATE INDEX IF NOT EXISTS idx_session_turns_session_created 
                        ON session_turns (session_id, created_at ASC);

                        CREATE INDEX IF NOT EXISTS idx_session_turns_thread_created
                        ON session_turns (thread_id, created_at ASC);
                    END IF;

                    -- chat_attachments table idempotent DDL
                    CREATE TABLE IF NOT EXISTS chat_attachments (
                        id UUID PRIMARY KEY,
                        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        workspace_type VARCHAR(20) NOT NULL DEFAULT 'reading',
                        filename VARCHAR(255) NOT NULL,
                        mime_type VARCHAR(64) NOT NULL,
                        size_bytes INTEGER NOT NULL,
                        storage_path VARCHAR(1024) NOT NULL,
                        text_summary TEXT NULL,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                        CONSTRAINT ck_chat_attachments_workspace_type
                            CHECK (workspace_type IN ('reading', 'graph', 'writing'))
                    );
                    CREATE INDEX IF NOT EXISTS ix_chat_attachments_user_id
                    ON chat_attachments (user_id);

                    -- draft_assets upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'draft_assets'
                    ) THEN
                        ALTER TABLE draft_assets
                            DROP CONSTRAINT IF EXISTS ck_draft_assets_mime_type;
                        ALTER TABLE draft_assets ADD CONSTRAINT ck_draft_assets_mime_type
                            CHECK (mime_type IN (
                                'image/png', 'image/jpeg', 'image/webp', 'application/pdf',
                                'application/postscript', 'text/plain', 'text/x-tex',
                                'application/x-tex', 'application/x-bibtex'
                            ));
                    END IF;

                    -- graph_nodes upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'graph_nodes'
                    ) THEN
                        ALTER TABLE graph_nodes DROP CONSTRAINT IF EXISTS ck_graph_nodes_type;
                        ALTER TABLE graph_nodes ADD CONSTRAINT ck_graph_nodes_type
                            CHECK (node_type IN (
                                'Paper', 'Method', 'Concept', 'Formula', 'Dataset', 'MetricResult'
                            ));
                    END IF;

                    -- graph_edges upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'graph_edges'
                    ) THEN
                        ALTER TABLE graph_edges 
                        ADD COLUMN IF NOT EXISTS page_number INTEGER NULL,
                        ADD COLUMN IF NOT EXISTS metadata_json JSONB NULL;

                        ALTER TABLE graph_edges DROP CONSTRAINT IF EXISTS ck_graph_edges_type;
                        ALTER TABLE graph_edges ADD CONSTRAINT ck_graph_edges_type
                            CHECK (edge_type IN (
                                'PROPOSES', 'EVALUATED_ON', 'ACHIEVES', 'CITES',
                                'REQUIRES', 'DERIVES_FROM', 'SOLVES_BOTTLENECK', 'DEFINED_IN',
                                'EXTENDS', 'CHALLENGES', 'SOLVES', 'COMPETES'
                            ));
                    END IF;

                    -- wiki_pages upgrades
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'wiki_pages'
                    ) THEN
                        ALTER TABLE wiki_pages DROP CONSTRAINT IF EXISTS ck_wiki_pages_page_type;
                        ALTER TABLE wiki_pages ADD CONSTRAINT ck_wiki_pages_page_type
                            CHECK (page_type IN (
                                'paper', 'formula', 'method', 'dataset',
                                'topic', 'research_gap', 'comparison', 'synthesis'
                            ));
                    END IF;

                    -- research_notes upgrades (highlight_color & session_id)
                    IF EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'research_notes'
                    ) THEN
                        ALTER TABLE research_notes 
                        ADD COLUMN IF NOT EXISTS highlight_color VARCHAR(24) DEFAULT 'amber';
                        ALTER TABLE research_notes 
                        ADD COLUMN IF NOT EXISTS session_id UUID NULL
                            REFERENCES research_sessions(id) ON DELETE SET NULL;

                        CREATE INDEX IF NOT EXISTS ix_research_notes_session_id
                        ON research_notes (session_id);
                    END IF;

                    -- Triggers for research_notes
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_trigger WHERE tgname = 'trg_research_notes_occ'
                    ) THEN
                        CREATE TRIGGER trg_research_notes_occ
                        BEFORE UPDATE ON research_notes
                        FOR EACH ROW EXECUTE FUNCTION handle_occ_and_timestamp();
                    END IF;

                    IF NOT EXISTS (
                        SELECT 1 FROM pg_trigger WHERE tgname = 'trg_research_notes_detached'
                    ) THEN
                        CREATE TRIGGER trg_research_notes_detached
                        BEFORE UPDATE ON research_notes
                        FOR EACH ROW EXECUTE FUNCTION handle_note_source_detached();
                    END IF;

                    -- Study Studio tables idempotent DDL
                    CREATE TABLE IF NOT EXISTS paper_scratchpads (
                        id UUID PRIMARY KEY,
                        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                        content TEXT NOT NULL DEFAULT '',
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                        CONSTRAINT uq_paper_scratchpads_user_document
                            UNIQUE (user_id, document_id)
                    );
                    CREATE INDEX IF NOT EXISTS ix_paper_scratchpads_user_id
                    ON paper_scratchpads (user_id);
                    CREATE INDEX IF NOT EXISTS ix_paper_scratchpads_document_id
                    ON paper_scratchpads (document_id);

                    CREATE TABLE IF NOT EXISTS lesson_folders (
                        id UUID PRIMARY KEY,
                        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        name VARCHAR(120) NOT NULL,
                        display_order INTEGER NOT NULL DEFAULT 0,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                        CONSTRAINT uq_lesson_folders_user_name
                            UNIQUE (user_id, name)
                    );
                    CREATE INDEX IF NOT EXISTS ix_lesson_folders_user_id
                    ON lesson_folders (user_id);
                    CREATE INDEX IF NOT EXISTS idx_lesson_folders_user_order
                    ON lesson_folders (user_id, display_order);

                    CREATE TABLE IF NOT EXISTS study_lessons (
                        id UUID PRIMARY KEY,
                        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        folder_id UUID NULL REFERENCES lesson_folders(id) ON DELETE SET NULL,
                        title VARCHAR(255) NOT NULL,
                        format_type VARCHAR(32) NOT NULL DEFAULT 'custom',
                        markdown_content TEXT NOT NULL DEFAULT '',
                        source_note_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
                        source_document_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
                        source_attributions JSONB NOT NULL DEFAULT '[]'::jsonb,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                        CONSTRAINT ck_study_lessons_format_type
                            CHECK (format_type IN (
                                '80_20_guide', 'literature_matrix', 'math_breakdown',
                                'active_recall', 'research_gaps', 'custom'
                            ))
                    );
                    ALTER TABLE study_lessons
                        DROP CONSTRAINT IF EXISTS ck_study_lessons_format_type;
                    ALTER TABLE study_lessons
                        ADD CONSTRAINT ck_study_lessons_format_type
                        CHECK (format_type IN (
                            '80_20_guide', 'literature_matrix', 'math_breakdown',
                            'active_recall', 'research_gaps', 'custom'
                        ));
                    CREATE INDEX IF NOT EXISTS ix_study_lessons_user_id
                    ON study_lessons (user_id);
                    CREATE INDEX IF NOT EXISTS ix_study_lessons_folder_id
                    ON study_lessons (folder_id);
                    CREATE INDEX IF NOT EXISTS idx_study_lessons_user_folder
                    ON study_lessons (user_id, folder_id, updated_at);

                    CREATE TABLE IF NOT EXISTS study_messages (
                        id UUID PRIMARY KEY,
                        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        thread_id UUID NOT NULL REFERENCES research_sessions(id) ON DELETE CASCADE,
                        role VARCHAR(20) NOT NULL,
                        content TEXT NOT NULL,
                        reasoning_trace TEXT NULL,
                        selected_note_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
                        synthesis_config JSONB NULL,
                        source_attributions JSONB NOT NULL DEFAULT '[]'::jsonb,
                        follow_up_suggestions JSONB NOT NULL DEFAULT '[]'::jsonb,
                        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
                        CONSTRAINT ck_study_messages_role
                            CHECK (role IN ('user', 'assistant'))
                    );
                    CREATE INDEX IF NOT EXISTS ix_study_messages_user_id
                    ON study_messages (user_id);
                    CREATE INDEX IF NOT EXISTS ix_study_messages_thread_id
                    ON study_messages (thread_id);
                    CREATE INDEX IF NOT EXISTS idx_study_messages_thread_time
                    ON study_messages (thread_id, created_at);
                END $$;
            """)
        )

        # 5. Create HNSW vector & GIN full-text indexes idempotently
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_document_chunks_embedding_hnsw "
                "ON document_chunks USING hnsw (embedding vector_cosine_ops);"
            )
        )
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_graph_nodes_embedding_hnsw "
                "ON graph_nodes USING hnsw (embedding vector_cosine_ops);"
            )
        )
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_folder_summaries_embedding_hnsw "
                "ON folder_community_summaries USING hnsw (embedding vector_cosine_ops);"
            )
        )
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_wiki_pages_embedding_hnsw "
                "ON wiki_pages USING hnsw (embedding vector_cosine_ops);"
            )
        )
        await conn.execute(
            text("""
                UPDATE document_chunks
                SET content_tsv =
                    to_tsvector('english', COALESCE(content, '')) ||
                    to_tsvector('simple', COALESCE(content, ''))
                WHERE content_tsv IS NULL;
            """)
        )
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_document_chunks_tsv "
                "ON document_chunks USING gin (content_tsv);"
            )
        )
        logger.info("database_schema_upgrades_ensured", dialect=dialect_name)
    else:
        await conn.run_sync(Base.metadata.create_all)
        logger.info("database_schema_upgrades_ensured", dialect=dialect_name)


async def run_standalone_migrations() -> None:
    """Run idempotent database schema migrations directly from CLI / CD pipeline."""
    from api.db.session import engine

    logger.info("starting_standalone_database_migrations")
    async with engine.begin() as conn:
        await ensure_database_schema(conn)
    await engine.dispose()
    logger.info("standalone_database_migrations_completed_successfully")


if __name__ == "__main__":
    import asyncio

    asyncio.run(run_standalone_migrations())
