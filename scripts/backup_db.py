"""Database backup and audit script for careerpilot_dev."""
import json
from datetime import datetime
from app.db.session import get_session_factory
from sqlalchemy import text

def create_backup():
    engine = get_session_factory().kw['bind']
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = f"backup_careerpilot_dev_{ts}.json"
    
    dump = {}
    with engine.connect() as conn:
        tables = conn.execute(text("""
            SELECT table_name FROM information_schema.tables 
            WHERE table_schema='public' AND table_type='BASE TABLE'
        """)).fetchall()
        
        for (t,) in tables:
            rows = conn.execute(text(f'SELECT * FROM "{t}"')).mappings().all()
            # Convert non-serializable objects to string
            dump[t] = [
                {k: (v.isoformat() if hasattr(v, 'isoformat') else v) for k, v in row.items()}
                for row in rows
            ]
            
    with open(backup_file, "w", encoding="utf-8") as f:
        json.dump(dump, f, indent=2)
        
    print(f"DATABASE_BACKUP_SAVED: {backup_file}")
    return backup_file

if __name__ == "__main__":
    create_backup()
