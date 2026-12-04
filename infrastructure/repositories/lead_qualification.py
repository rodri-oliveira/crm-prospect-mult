"""Recover explicit legacy qualification once; never infer it from free text."""
import json

from application.shared.status import STATUS_LEADS
from application.shared.workflow import TERMINAL
from infrastructure.repositories.prospect_filters import search_text

REPAIR_KEY = 'lead_qualification_v1'
STAGES = {search_text(s): s for s in STATUS_LEADS if s != 'Cliente ativo'}


def prospect_lead_status(value):
    return STAGES.get(search_text((value or '').strip()), 'Novo Lead')


def repair_legacy_leads(conn):
    """Called during startup in one transaction, with a before/after audit trail."""
    conn.execute('BEGIN IMMEDIATE')
    try:
        conn.execute('''CREATE TABLE IF NOT EXISTS crm_data_migrations (
            name TEXT PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS crm_lead_repair_audit (
            migration TEXT NOT NULL, lead_id INTEGER NOT NULL,
            before_json TEXT NOT NULL, after_json TEXT NOT NULL,
            PRIMARY KEY(migration,lead_id))''')
        if conn.execute('SELECT 1 FROM crm_data_migrations WHERE name=?', (REPAIR_KEY,)).fetchone():
            conn.commit()
            return
        for row in conn.execute('SELECT id,status,cidade,estado FROM leads').fetchall():
            lead = dict(row)
            sources = conn.execute('SELECT * FROM prospeccao_temp WHERE convertido_lead_id=?', (lead['id'],)).fetchall()
            source = dict(sources[0]) if len(sources) == 1 else {}
            segments = [r[0] for r in conn.execute('SELECT segmento FROM segmentos_loja WHERE lead_id=?', (lead['id'],))]
            before = {**lead, 'segmentos': segments}
            changes = {}
            for field in ('cidade','estado'):
                if not (lead[field] or '').strip() and (source.get(field) or '').strip():
                    changes[field] = source[field].strip()
            # Only generic legacy status is repaired. Keep explicit current decisions.
            if search_text((lead['status'] or '').strip()) in ('', 'novo lead'):
                stage = None
                for contact in conn.execute('SELECT resultado FROM contatos WHERE lead_id=? ORDER BY datetime(data) DESC,id DESC', (lead['id'],)):
                    candidate = STAGES.get(search_text((contact[0] or '').strip()))
                    if candidate and candidate not in ('Novo Lead','Sem contato'):
                        stage = candidate
                        break
                    if search_text((contact[0] or '').strip()) == 'cliente ativo':
                        stage = 'Cliente ativo'
                        break
                if not stage:
                    stage = prospect_lead_status(source.get('status_prospeccao'))
                # Do not activate or close a client as a side effect of repairing data.
                if stage not in TERMINAL | {'Novo Lead','Cliente ativo'}:
                    changes['status'] = stage
            new_segments = segments
            if not any((s or '').strip() for s in segments) and source.get('segmento'):
                new_segments = list(dict.fromkeys(s.strip() for s in source['segmento'].split(',') if s.strip()))
            if changes or new_segments != segments:
                conn.execute('INSERT INTO crm_lead_repair_audit VALUES (?,?,?,?)',
                             (REPAIR_KEY,lead['id'],json.dumps(before,ensure_ascii=False),
                              json.dumps({**lead,**changes,'segmentos':new_segments},ensure_ascii=False)))
                if changes:
                    conn.execute('UPDATE leads SET '+','.join(f'{key}=?' for key in changes)+' WHERE id=?', [*changes.values(),lead['id']])
                if new_segments != segments:
                    conn.execute('DELETE FROM segmentos_loja WHERE lead_id=?', (lead['id'],))
                    conn.executemany('INSERT INTO segmentos_loja (lead_id,segmento) VALUES (?,?)', [(lead['id'],s) for s in new_segments])
        conn.execute('INSERT INTO crm_data_migrations(name) VALUES (?)', (REPAIR_KEY,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
