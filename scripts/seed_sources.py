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
    """Legacy company ATS seeding is retired. Keep existing records archived and disabled."""
    session_factory = get_session_factory()
    with session_factory() as db:
        for ats, token, name, careers_url, _enabled in VERIFIED_SOURCES:
            source_key = f"{ats}:{token}"
            existing = db.scalar(select(Source).where(Source.name == source_key))
            if existing is not None:
                existing.enabled = False
                existing.is_archived = True
        db.commit()
        print("Legacy company ATS sources verified as disabled/archived.")


if __name__ == "__main__":
    seed_sources()
