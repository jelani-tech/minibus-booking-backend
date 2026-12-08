"""Move password_resets to app_auth schema and ensure app_auth tables exist.

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-12-08 23:10:00.000000

Sur Supabase, le schéma `auth` appartient à `supabase_admin` : la création
d'objets applicatifs y échoue avec SQLSTATE 42501. Les tables d'auth
applicative vivent donc dans `app_auth` (schéma non exposé par PostgREST).
"""
from alembic import op

# revision identifiers, used by Alembic.
revision = 'd5e6f7a8b9c0'
down_revision = 'c4d5e6f7a8b9'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("create extension if not exists pgcrypto;")
    op.execute("create schema if not exists app_auth;")

    op.execute(
        """
        create table if not exists app_auth.password_resets (
            id         uuid primary key default gen_random_uuid(),
            phone      text not null,
            email      text not null,
            otp_code   text not null,
            expires_at timestamptz not null,
            used       boolean not null default false,
            created_at timestamptz not null default timezone('utc', now())
        );
        """
    )
    op.execute(
        "create index if not exists password_resets_phone_idx on app_auth.password_resets (phone);"
    )
    op.execute(
        "create index if not exists password_resets_email_idx on app_auth.password_resets (lower(email));"
    )
    op.execute(
        "create index if not exists password_resets_expires_at_idx on app_auth.password_resets (expires_at);"
    )

    # Si une base locale avait déjà créé auth.password_resets via e39e99f5e548,
    # rapatrier les lignes avant de supprimer l'ancienne table. Sur Supabase,
    # to_regclass('auth.password_resets') vaut NULL et ne touche pas au schéma auth.
    op.execute(
        """
        do $$
        begin
            if to_regclass('auth.password_resets') is not null then
                insert into app_auth.password_resets
                    (id, phone, email, otp_code, expires_at, used, created_at)
                select id, phone, email, otp_code, expires_at, used, created_at
                from auth.password_resets
                on conflict (id) do nothing;

                drop table auth.password_resets;
            end if;
        end
        $$;
        """
    )

    # Synchronisation idempotente des colonnes auth_user_id et des autres tables app_auth.
    op.execute(
        """
        alter table public.customers
            add column if not exists auth_user_id uuid unique references auth.users(id) on delete set null;
        """
    )
    op.execute(
        "create index if not exists customers_auth_user_id_idx on public.customers (auth_user_id);"
    )
    op.execute(
        "alter table public.drivers add column if not exists auth_user_id uuid references auth.users(id);"
    )
    op.execute(
        "create unique index if not exists drivers_auth_user_id_unique_idx on public.drivers (auth_user_id);"
    )

    op.execute(
        """
        create table if not exists app_auth.refresh_tokens (
            id             uuid primary key default gen_random_uuid(),
            session_id     uuid not null,
            user_id        uuid not null references auth.users(id) on delete cascade,
            audience       text not null,
            token_hash     text not null unique,
            device_id      text,
            expires_at     timestamptz not null,
            revoked_at     timestamptz,
            revoked_reason text,
            created_at     timestamptz not null default timezone('utc', now())
        );
        """
    )
    op.execute(
        "create index if not exists refresh_tokens_session_idx on app_auth.refresh_tokens (session_id);"
    )
    op.execute(
        "create index if not exists refresh_tokens_user_idx on app_auth.refresh_tokens (user_id);"
    )
    op.execute(
        "create index if not exists refresh_tokens_hash_idx on app_auth.refresh_tokens (token_hash);"
    )

    op.execute(
        """
        create table if not exists app_auth.user_pins (
            user_id              uuid primary key references auth.users(id) on delete cascade,
            pin_hash             text not null,
            must_change_pin      boolean not null default true,
            failed_attempts      integer not null default 0,
            device_id            text,
            device_registered_at timestamptz,
            locked_at            timestamptz,
            pin_changed_at       timestamptz,
            created_at           timestamptz not null default timezone('utc', now()),
            updated_at           timestamptz not null default timezone('utc', now())
        );
        """
    )

    op.execute(
        """
        create table if not exists app_auth.login_attempts (
            id             uuid primary key default gen_random_uuid(),
            user_id        uuid references auth.users(id) on delete cascade,
            audience       text not null,
            phone          text not null,
            device_id      text,
            ip_address     text,
            user_agent     text,
            success        boolean not null,
            failure_reason text,
            created_at     timestamptz not null default timezone('utc', now())
        );
        """
    )
    op.execute(
        "create index if not exists login_attempts_phone_idx on app_auth.login_attempts (phone);"
    )
    op.execute(
        "create index if not exists login_attempts_created_idx on app_auth.login_attempts (created_at desc);"
    )

    op.execute("alter table app_auth.password_resets enable row level security;")
    op.execute("alter table app_auth.refresh_tokens enable row level security;")
    op.execute("alter table app_auth.user_pins enable row level security;")
    op.execute("alter table app_auth.login_attempts enable row level security;")


def downgrade():
    # Ne recrée pas de table dans `auth` : ce schéma appartient à Supabase Auth.
    op.execute("drop index if exists app_auth.password_resets_expires_at_idx;")
    op.execute("drop index if exists app_auth.password_resets_email_idx;")
    op.execute("drop index if exists app_auth.password_resets_phone_idx;")
    op.execute("drop table if exists app_auth.password_resets;")
