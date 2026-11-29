"""Seed verified ATS sources into database."""
from sqlalchemy import select
from app.db.session import get_session_factory
from app.models.discovery import Source

VERIFIED_SOURCES = [
    # ATS permitted public endpoints: (ats_type, token, company_name, careers_url, enabled)
    ("greenhouse", "vercel", "Vercel", "https://vercel.com/careers", True),
    ("greenhouse", "cloudflare", "Cloudflare", "https://www.cloudflare.com/careers", True),
    ("greenhouse", "scaleai", "Scale AI", "https://scale.com/careers", True),
    ("greenhouse", "stripe", "Stripe", "https://stripe.com/jobs", True),
    ("greenhouse", "figma", "Figma", "https://www.figma.com/careers", True),
    ("greenhouse", "datadog", "Datadog", "https://www.datadoghq.com/careers", True),
    ("greenhouse", "coinbase", "Coinbase", "https://www.coinbase.com/careers", True),
    ("greenhouse", "instacart", "Instacart", "https://instacart.careers", True),
    ("greenhouse", "gitlab", "GitLab", "https://about.gitlab.com/jobs", True),
    ("greenhouse", "elastic", "Elastic", "https://www.elastic.co/about/careers", True),
    ("greenhouse", "mongodb", "MongoDB", "https://www.mongodb.com/careers", True),
    ("greenhouse", "canonical", "Canonical", "https://canonical.com/careers", True),
    ("greenhouse", "inmobi", "InMobi", "https://www.inmobi.com/company/careers", True),
    ("lever", "spotify", "Spotify", "https://www.lifeatspotify.com/jobs", True),
    ("lever", "palantir", "Palantir", "https://www.palantir.com/careers", True),
    ("lever", "cred", "CRED", "https://careers.cred.club", True),
    ("lever", "meesho", "Meesho", "https://meesho.io/careers", True),
    ("ashby", "ramp", "Ramp", "https://ramp.com/careers", True),
    ("ashby", "replit", "Replit", "https://replit.com/careers", True),
    ("ashby", "synthesia", "Synthesia", "https://www.synthesia.io/careers", True),
    ("ashby", "linear", "Linear", "https://linear.app/careers", True),
    ("ashby", "perplexity", "Perplexity AI", "https://www.perplexity.ai/hub/careers", True),
    ("ashby", "cursor", "Cursor (Anysphere)", "https://www.cursor.com/careers", True),
    ("ashby", "resend", "Resend", "https://resend.com/careers", True),
    ("ashby", "notion", "Notion", "https://www.notion.so/careers", True),
    ("ashby", "sentry", "Sentry", "https://sentry.io/careers", True),
    ("ashby", "supabase", "Supabase", "https://supabase.com/careers", True),
    # Watchlist entries with official career URLs (manual/tracked)
    ("manual_watchlist", "rivexta", "Rivexta", "https://rivexta.com/careers", False),
    ("manual_watchlist", "auroscale", "Auroscale", "https://auroscale.com/careers", False),
    ("manual_watchlist", "digital_dictionary", "Digital Dictionary", "https://digitaldictionary.in/careers", False),
    ("manual_watchlist", "better", "Better", "https://better.com/about-us/careers", False),
    ("manual_watchlist", "the_paddock", "The Paddock", "https://thepaddock.io/careers", False),
]


def seed_sources() -> None:
    session_factory = get_session_factory()
    with session_factory() as db:
        for ats, token, name, careers_url, enabled in VERIFIED_SOURCES:
            source_key = f"{ats}:{token}"
            existing = db.scalar(select(Source).where(Source.name == source_key))
            if existing is None:
                # Also check old-style name
                existing_old = db.scalar(select(Source).where(Source.name == ats, Source.board_identifier == token))
                if existing_old:
                    existing_old.name = source_key
                    existing_old.company_name = name
                    existing_old.careers_url = careers_url
                    existing_old.enabled = enabled
                    continue
                db.add(
                    Source(
                        name=source_key,
                        board_identifier=token,
                        company_name=name,
                        careers_url=careers_url,
                        enabled=enabled,
                    )
                )
            else:
                existing.board_identifier = token
                existing.company_name = name
                existing.careers_url = careers_url
                existing.enabled = enabled
        db.commit()
        print("Successfully seeded verified sources.")


if __name__ == "__main__":
    seed_sources()
