"""
Dictionary Manager — Streamlit App
Manages mn_dictionary_master & mn_dictionary_master_child tables.
Tab 1: Upload PHP dictionary files → preview → post/generate SQL
Tab 2: CRUD with role-based policy & smart autocomplete from mn_para_menu
"""

import streamlit as st
import psycopg2
import psycopg2.extras
import json
import re
import pandas as pd
from datetime import datetime
from io import StringIO

# ══════════════════════════════════════════════════════════════
#  CONFIG
# ══════════════════════════════════════════════════════════════
DB_CONFIG = {
    "host": "ep-round-lake-atvplen2-pooler.c-9.us-east-1.aws.neon.tech",
    "database": "neondb",
    "port": 5432,
    "user": "neondb_owner",
    "password": "npg_YMgXe9aZ2Lir",
    "sslmode": "require",
}

ROLE_OPTIONS = ["Developer", "System Analyst", "Business Analyst", "Implementor"]

API_POINTER_TEMPLATES = [
    "methods=get_data&classin=",
    "type=get_owner_dan_rekening",
    "methods=getRow",
    "methods=getData",
    "methods=cf_mast&classin=",
    "methods=searchPersetujuan",
    "__custom__",
]

# ══════════════════════════════════════════════════════════════
#  CUSTOM CSS
# ══════════════════════════════════════════════════════════════
CUSTOM_CSS = """
<style>
    /* ---- general ---- */
    .block-container { padding-top: 1.5rem; }
    div[data-testid="stTabs"] button[data-baseweb="tab"] {
        font-size: 1.05rem; font-weight: 600; padding: 0.6rem 1.6rem;
    }
    /* badges */
    .badge { display:inline-block; padding:2px 10px; border-radius:12px;
             font-size:0.78rem; font-weight:600; margin-right:4px; }
    .badge-single   { background:#e0f2fe; color:#0369a1; }
    .badge-array    { background:#fef3c7; color:#92400e; }
    .badge-computed { background:#ede9fe; color:#6d28d9; }
    .badge-active   { background:#d1fae5; color:#065f46; }
    .badge-inactive { background:#fee2e2; color:#991b1b; }
    /* section title */
    .section-title {
        font-size:1.1rem; font-weight:700; margin:1rem 0 0.4rem 0;
        padding-bottom:4px; border-bottom:2px solid #e5e7eb;
    }
    /* info card */
    .info-card {
        background: linear-gradient(135deg, #f0f9ff 0%, #e0f2fe 100%);
        border-left:4px solid #0284c7; border-radius:8px;
        padding:12px 16px; margin:8px 0;
    }
    .info-card-warn {
        background: linear-gradient(135deg, #fffbeb 0%, #fef3c7 100%);
        border-left:4px solid #d97706;
    }
    .stDataFrame { border-radius: 8px; }
</style>
"""


# ══════════════════════════════════════════════════════════════
#  DATABASE HELPERS
# ══════════════════════════════════════════════════════════════
@st.cache_resource(ttl=300)
def get_conn():
    try:
        if "connections" in st.secrets:
            conn = psycopg2.connect(
                host=st.secrets["connections"]["postgresql"]["host"],
                port=st.secrets["connections"]["postgresql"]["port"],
                database=st.secrets["connections"]["postgresql"]["database"],
                user=st.secrets["connections"]["postgresql"]["username"],
                password=st.secrets["connections"]["postgresql"]["password"],
                sslmode="require"  # 
            )
        else:
            conn = psycopg2.connect(
                host=DB_CONFIG["host"],
                database=DB_CONFIG["database"],
                port=DB_CONFIG["port"],
                user=DB_CONFIG["user"],
                password=DB_CONFIG["password"],
                sslmode="require"  #
            )
        conn.autocommit = False
        return conn
    except Exception as e:
        return None


def _fresh_conn():
    """Non-cached connection for write ops."""
    try:
        # Hapus parameter 'options', tambahkan sslmode
        conn = psycopg2.connect(
            host=DB_CONFIG["host"],
            database=DB_CONFIG["database"],
            port=DB_CONFIG["port"],
            user=DB_CONFIG["user"],
            password=DB_CONFIG["password"],
            sslmode="require"  # Wajib untuk Neon
        )
        conn.autocommit = False
        return conn
    except Exception as e:
        st.error(f"❌ DB connection failed: {e}")
        return None


def fetch_para_menu():
    """Fetch mn_para_menu for autocomplete (menugrp, progid, appcode)."""
    conn = _fresh_conn()
    if not conn:
        return pd.DataFrame()
    try:
        df = pd.read_sql(
            "SELECT id, progid, prognm, menugrp, appcode, header "
            "FROM \"data\".mn_para_menu ORDER BY menugrp, progid",
            conn,
        )
        return df
    except Exception as e:
        st.error(f"Error fetching mn_para_menu: {e}")
        return pd.DataFrame()
    finally:
        conn.close()


def fetch_master(filters=None):
    """Fetch mn_dictionary_master rows."""
    conn = _fresh_conn()
    if not conn:
        return pd.DataFrame()
    try:
        q = "SELECT * FROM data.mn_dictionary_master"
        params = []
        clauses = []
        if filters:
            if filters.get("menu_grp"):
                clauses.append("menu_grp = %s")
                params.append(filters["menu_grp"])
            if filters.get("prog_id"):
                clauses.append("prog_id = %s")
                params.append(filters["prog_id"])
        if clauses:
            q += " WHERE " + " AND ".join(clauses)
        q += " ORDER BY prog_id, sort_order"
        return pd.read_sql(q, conn, params=params or None)
    except Exception as e:
        st.error(f"Error fetching dictionary_master: {e}")
        return pd.DataFrame()
    finally:
        conn.close()


def fetch_children(parent_id):
    conn = _fresh_conn()
    if not conn:
        return pd.DataFrame()
    try:
        return pd.read_sql(
            "SELECT * FROM data.mn_dictionary_master_child WHERE dict_field_id=%s ORDER BY sort_order",
            conn,
            params=(parent_id,),
        )
    except Exception as e:
        st.error(f"Error fetching children: {e}")
        return pd.DataFrame()
    finally:
        conn.close()


def execute_sql(sql, params=None, fetch=False):
    conn = _fresh_conn()
    if not conn:
        return None
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(sql, params)
        result = cur.fetchall() if fetch else None
        conn.commit()
        return result
    except Exception as e:
        conn.rollback()
        st.error(f"SQL Error: {e}")
        return None
    finally:
        conn.close()


def insert_master_record(rec):
    sql = """INSERT INTO data.mn_dictionary_master
             (menu_grp, prog_id, app_code, field_json, label, type,
              api_pointer, path, other_column,
              comp_operation, comp_source, comp_formula, comp_filter,
              sort_order, is_active)
             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
             RETURNING id"""
    params = (
        rec.get("menu_grp"), rec["prog_id"], rec.get("app_code"),
        rec["field_json"], rec["label"], rec["type"],
        rec.get("api_pointer"), rec.get("path"), rec.get("other_column"),
        rec.get("comp_operation"), rec.get("comp_source"),
        rec.get("comp_formula"), rec.get("comp_filter"),
        rec.get("sort_order", 0), rec.get("is_active", True),
    )
    rows = execute_sql(sql, params, fetch=True)
    return rows[0]["id"] if rows else None


def insert_child_record(parent_id, child):
    sql = """INSERT INTO data.mn_dictionary_master_child
             (dict_field_id, col_key, col_label, col_path, sort_order, is_active)
             VALUES (%s,%s,%s,%s,%s,%s) RETURNING id"""
    params = (
        parent_id, child["col_key"], child["col_label"],
        child.get("col_path", ""), child.get("sort_order", 0),
        child.get("is_active", True),
    )
    rows = execute_sql(sql, params, fetch=True)
    return rows[0]["id"] if rows else None


def update_master_record(rec_id, data):
    sets = []
    params = []
    for k, v in data.items():
        sets.append(f"{k} = %s")
        params.append(v)
    sets.append("updated_at = NOW()")
    params.append(rec_id)
    sql = f"UPDATE data.mn_dictionary_master SET {', '.join(sets)} WHERE id = %s"
    execute_sql(sql, params)


def update_child_record(child_id, data):
    sets = []
    params = []
    for k, v in data.items():
        sets.append(f"{k} = %s")
        params.append(v)
    sets.append("updated_at = NOW()")
    params.append(child_id)
    sql = f"UPDATE data.mn_dictionary_master_child SET {', '.join(sets)} WHERE id = %s"
    execute_sql(sql, params)


def delete_master_record(rec_id):
    execute_sql("DELETE FROM data.mn_dictionary_master WHERE id = %s", (rec_id,))


def delete_child_record(child_id):
    execute_sql("DELETE FROM data.mn_dictionary_master_child WHERE id = %s", (child_id,))


# ══════════════════════════════════════════════════════════════
#  PHP DICTIONARY PARSER
# ══════════════════════════════════════════════════════════════
def tokenize_php(text):
    tokens = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c in " \t\n\r":
            i += 1
            continue
        if text[i : i + 2] == "=>":
            tokens.append(("ARROW",))
            i += 2
            continue
        if c == "[":
            tokens.append(("LB",))
            i += 1
            continue
        if c == "]":
            tokens.append(("RB",))
            i += 1
            continue
        if c == ",":
            tokens.append(("COMMA",))
            i += 1
            continue
        if c == ";":
            i += 1
            continue
        if c in ('"', "'"):
            q = c
            j = i + 1
            s = ""
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    nc = text[j + 1]
                    if nc == "/":
                        s += "/"
                    elif nc == "n":
                        s += "\n"
                    elif nc == "t":
                        s += "\t"
                    elif nc == q:
                        s += q
                    else:
                        s += nc
                    j += 2
                elif text[j] == q:
                    j += 1
                    break
                else:
                    s += text[j]
                    j += 1
            tokens.append(("STR", s))
            i = j
            continue
        if c == "n" and text[i : i + 4] == "null" and (i + 4 >= n or not text[i + 4].isalnum()):
            tokens.append(("NULL",))
            i += 4
            continue
        if c == "t" and text[i : i + 4] == "true" and (i + 4 >= n or not text[i + 4].isalnum()):
            tokens.append(("BOOL", True))
            i += 4
            continue
        if c == "f" and text[i : i + 5] == "false" and (i + 5 >= n or not text[i + 5].isalnum()):
            tokens.append(("BOOL", False))
            i += 5
            continue
        if c.isdigit() or (c == "-" and i + 1 < n and text[i + 1].isdigit()):
            j = i + 1
            while j < n and (text[j].isdigit() or text[j] == "."):
                j += 1
            ns = text[i:j]
            tokens.append(("NUM", float(ns) if "." in ns else int(ns)))
            i = j
            continue
        i += 1
    return tokens


def _parse_val(tokens, pos):
    if pos >= len(tokens):
        return None, pos
    t = tokens[pos]
    if t[0] == "LB":
        return _parse_arr(tokens, pos)
    if t[0] == "STR":
        return t[1], pos + 1
    if t[0] == "NUM":
        return t[1], pos + 1
    if t[0] == "NULL":
        return None, pos + 1
    if t[0] == "BOOL":
        return t[1], pos + 1
    return None, pos + 1


def _parse_arr(tokens, pos):
    """Parse PHP array from token pos (LB). Returns (dict | list, next_pos)."""
    assert tokens[pos][0] == "LB"
    pos += 1
    # detect assoc: scan for ARROW at depth 0
    is_assoc = False
    depth = 0
    for i in range(pos, len(tokens)):
        tt = tokens[i][0]
        if tt == "LB":
            depth += 1
        elif tt == "RB":
            if depth == 0:
                break
            depth -= 1
        elif tt == "ARROW" and depth == 0:
            is_assoc = True
            break

    if is_assoc:
        d = {}
        while pos < len(tokens) and tokens[pos][0] != "RB":
            key, pos = _parse_val(tokens, pos)
            if pos < len(tokens) and tokens[pos][0] == "ARROW":
                pos += 1
            val, pos = _parse_val(tokens, pos)
            if key is not None:
                d[key] = val
            if pos < len(tokens) and tokens[pos][0] == "COMMA":
                pos += 1
        if pos < len(tokens) and tokens[pos][0] == "RB":
            pos += 1
        return d, pos
    else:
        lst = []
        while pos < len(tokens) and tokens[pos][0] != "RB":
            val, pos = _parse_val(tokens, pos)
            lst.append(val)
            if pos < len(tokens) and tokens[pos][0] == "COMMA":
                pos += 1
        if pos < len(tokens) and tokens[pos][0] == "RB":
            pos += 1
        return lst, pos


def parse_php_dictionary(content: str, filename: str = ""):
    """Parse PHP dictionary file → list of record dicts."""
    # derive module name from filename
    module_name = None
    if filename:
        m = re.match(r"([A-Z]{2,6}\d{4})", filename)
        if m:
            module_name = m.group(1)

    # strip PHP wrapper & comments
    content = re.sub(r"<\?php|\?>", "", content)
    content = re.sub(r"//.*$", "", content, flags=re.MULTILINE)
    content = re.sub(r"/\*.*?\*/", "", content, flags=re.DOTALL)
    content = re.sub(r"\$\w+\s*=\s*", "", content, flags=re.MULTILINE)

    tokens = tokenize_php(content)
    if not tokens:
        return [], module_name
    raw, _ = _parse_val(tokens, 0)
    if not isinstance(raw, dict):
        return [], module_name

    def _is_field_def(d):
        """Return True if dict looks like a field definition (has 'type' or 'label' or 'api_pointer')."""
        if not isinstance(d, dict):
            return False
        return any(k in d for k in ("type", "label", "api_pointer", "path"))

    def _is_sub_module_container(d):
        """Return True if dict is a container of sub-modules (values are dicts of field-defs),
        not a flat fields dict. Used to detect 3-level nesting like LNMA0025."""
        if not isinstance(d, dict):
            return False
        if not d:
            return False
        # A sub-module container: its values are dicts of field-defs, not field-defs themselves
        # i.e. the values don't have 'type'/'label' directly, but their children do
        for v in d.values():
            if not isinstance(v, dict):
                return False
            # if any value is directly a field def, this is a flat fields dict
            if _is_field_def(v):
                return False
        return True

    def _build_records(prog_id, fields, menu_grp):
        """Build record list from a flat fields dict for a given prog_id."""
        recs = []
        sort_idx = 0
        for fkey, fdef in fields.items():
            if not isinstance(fdef, dict):
                continue
            sort_idx += 1
            ftype = fdef.get("type", "single")
            path_val = fdef.get("path", "")
            other_col = None
            if path_val and "other_column" in str(path_val):
                parts = str(path_val).split(".")
                for pi, p in enumerate(parts):
                    if p == "other_column" and pi + 1 < len(parts):
                        other_col = parts[pi + 1]
                        break

            rec = {
                "menu_grp": menu_grp,
                "prog_id": prog_id,
                "app_code": None,
                "field_json": fkey,
                "label": fdef.get("label", ""),
                "type": ftype,
                "api_pointer": fdef.get("api_pointer", ""),
                "path": path_val if isinstance(path_val, str) else str(path_val),
                "other_column": other_col,
                "comp_operation": fdef.get("operation"),
                "comp_source": fdef.get("source_array") if isinstance(fdef.get("source_array"), str) else str(fdef.get("source_array", "")) if fdef.get("source_array") else None,
                "comp_formula": fdef.get("sum_field"),
                "comp_filter": json.dumps(fdef["filter"]) if fdef.get("filter") else None,
                "sort_order": sort_idx,
                "is_active": True,
                "children": [],
            }
            if ftype == "array" and "row_template" in fdef:
                rt = fdef["row_template"]
                if isinstance(rt, dict):
                    ci = 0
                    for ck, cv in rt.items():
                        ci += 1
                        rec["children"].append(
                            {
                                "col_key": ck,
                                "col_label": cv.get("label", "") if isinstance(cv, dict) else "",
                                "col_path": cv.get("path", "") if isinstance(cv, dict) else "",
                                "sort_order": ci,
                                "is_active": True,
                            }
                        )
            recs.append(rec)
        return recs

    records = []
    for outer_key, outer_val in raw.items():
        if not isinstance(outer_val, dict):
            continue

        # Detect 3-level nesting: outer_key (e.g. LNMA0025) → sub_key (e.g. LNMA0020B) → fields
        # vs 2-level: outer_key (e.g. CFMA0002 or CFTB0001) → fields
        if _is_sub_module_container(outer_val):
            # 3-level: outer_key is the router; its children are the actual prog_ids
            menu_grp = outer_key
            for sub_prog_id, sub_fields in outer_val.items():
                if not isinstance(sub_fields, dict):
                    continue
                # prog_id = the sub key (e.g. LNMA0025A, LNMA0020B, LNMA0020D)
                # This is the canonical prog_id — NOT the classin in api_pointer
                records.extend(_build_records(sub_prog_id, sub_fields, menu_grp))
        else:
            # 2-level: outer_key is itself a prog_id (or the module itself)
            has_sub = module_name is not None and outer_key != module_name
            menu_grp = module_name if has_sub else None
            records.extend(_build_records(outer_key, outer_val, menu_grp))

    return records, module_name


# ══════════════════════════════════════════════════════════════
#  SQL GENERATOR
# ══════════════════════════════════════════════════════════════
def _sql_val(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def generate_insert_sql(records):
    lines = ["-- Generated INSERT statements", f"-- {datetime.now().isoformat()}", ""]
    for r in records:
        cols = [
            "menu_grp", "prog_id", "app_code", "field_json", "label", "type",
            "api_pointer", "path", "other_column",
            "comp_operation", "comp_source", "comp_formula", "comp_filter",
            "sort_order", "is_active",
        ]
        vals = [_sql_val(r.get(c)) for c in cols]
        lines.append(
            f"INSERT INTO data.mn_dictionary_master ({', '.join(cols)})\n"
            f"  VALUES ({', '.join(vals)});"
        )
        if r.get("children"):
            lines.append("-- children for: " + r["field_json"])
            for ch in r["children"]:
                lines.append(
                    f"INSERT INTO data.mn_dictionary_master_child "
                    f"(dict_field_id, col_key, col_label, col_path, sort_order, is_active)\n"
                    f"  VALUES (currval('mn_dictionary_master_id_seq'), "
                    f"{_sql_val(ch['col_key'])}, {_sql_val(ch['col_label'])}, "
                    f"{_sql_val(ch.get('col_path',''))}, {_sql_val(ch.get('sort_order',0))}, TRUE);"
                )
        lines.append("")
    return "\n".join(lines)


def generate_update_sql(records):
    lines = ["-- Generated UPDATE statements (UPSERT logic)", f"-- {datetime.now().isoformat()}", ""]
    for r in records:
        lines.append(
            f"UPDATE data.mn_dictionary_master SET\n"
            f"  label       = {_sql_val(r['label'])},\n"
            f"  type        = {_sql_val(r['type'])},\n"
            f"  api_pointer = {_sql_val(r.get('api_pointer'))},\n"
            f"  path        = {_sql_val(r.get('path'))},\n"
            f"  other_column= {_sql_val(r.get('other_column'))},\n"
            f"  comp_operation = {_sql_val(r.get('comp_operation'))},\n"
            f"  comp_source    = {_sql_val(r.get('comp_source'))},\n"
            f"  comp_formula   = {_sql_val(r.get('comp_formula'))},\n"
            f"  comp_filter    = {_sql_val(r.get('comp_filter'))},\n"
            f"  sort_order  = {_sql_val(r.get('sort_order',0))},\n"
            f"  is_active   = {_sql_val(r.get('is_active', True))},\n"
            f"  updated_at  = NOW()\n"
            f"WHERE prog_id = {_sql_val(r['prog_id'])} AND field_json = {_sql_val(r['field_json'])};\n"
        )
    return "\n".join(lines)


# ══════════════════════════════════════════════════════════════
#  HELPER: type badge
# ══════════════════════════════════════════════════════════════
def type_badge(t):
    cls = {"single": "badge-single", "array": "badge-array", "computed": "badge-computed"}.get(t, "badge-single")
    return f'<span class="badge {cls}">{t}</span>'


def active_badge(v):
    if v:
        return '<span class="badge badge-active">Active</span>'
    return '<span class="badge badge-inactive">Inactive</span>'


# ══════════════════════════════════════════════════════════════
#  TAB 1 — UPLOAD DICTIONARY
# ══════════════════════════════════════════════════════════════
def render_tab_upload():
    st.markdown('<div class="section-title">📤 Upload PHP Dictionary File</div>', unsafe_allow_html=True)

    uploaded = st.file_uploader(
        "Pilih file dictionary (.php)", type=["php"], key="upload_dict"
    )

    if uploaded:
        content = uploaded.read().decode("utf-8", errors="replace")
        fname = uploaded.name
        records, module_name = parse_php_dictionary(content, fname)

        if not records:
            st.warning("⚠️ Tidak ada data field yang berhasil di-parse dari file ini.")
            return

        st.success(f"✅ Parsed **{len(records)}** fields dari modul **{module_name or 'unknown'}**")

        # try to enrich app_code from mn_para_menu
        # NOTE: match by prog_id saja (bukan AND menugrp), karena prog_id sub-modul
        # (misal CFTB0001) bisa beda dengan menu_grp induknya (misal CFMA0002).
        # Kunci kebenaran ada di prog_id, bukan di classin di api_pointer.
        para_menu = fetch_para_menu()
        if not para_menu.empty:
            for r in records:
                mask = para_menu["progid"] == r["prog_id"]
                matches = para_menu[mask]
                if not matches.empty:
                    r["app_code"] = matches.iloc[0]["appcode"]

        # store in session
        st.session_state["upload_records"] = records
        st.session_state["upload_module"] = module_name

    # ─── DATA GRID ───
    records = st.session_state.get("upload_records", [])
    if not records:
        st.info("Upload file dictionary PHP untuk mulai.")
        return

    # build display df
    display = []
    for i, r in enumerate(records):
        display.append(
            {
                "#": i + 1,
                "menu_grp": r.get("menu_grp") or "",
                "prog_id": r["prog_id"],
                "app_code": r.get("app_code") or "",
                "field_json": r["field_json"],
                "label": r["label"],
                "type": r["type"],
                "api_pointer": r.get("api_pointer", ""),
                "path": r.get("path", ""),
                "other_column": r.get("other_column", ""),
                "children_count": len(r.get("children", [])),
                "is_active": r.get("is_active", True),
            }
        )
    df = pd.DataFrame(display)

    st.markdown('<div class="section-title">Preview Data</div>', unsafe_allow_html=True)

    # filters
    col_f1, col_f2 = st.columns(2)
    prog_ids = sorted(set(r["prog_id"] for r in records))
    with col_f1:
        sel_prog = st.selectbox("Filter Prog ID", ["-- Semua --"] + prog_ids, key="up_fprog")
    with col_f2:
        sel_type = st.selectbox("Filter Type", ["-- Semua --", "single", "array", "computed"], key="up_ftype")

    mask = pd.Series([True] * len(df))
    if sel_prog != "-- Semua --":
        mask = mask & (df["prog_id"] == sel_prog)
    if sel_type != "-- Semua --":
        mask = mask & (df["type"] == sel_type)

    st.dataframe(
        df[mask],
        use_container_width=True,
        height=min(400, 35 * len(df[mask]) + 40),
        hide_index=True,
        column_config={
            "#": st.column_config.NumberColumn(width="small"),
            "menu_grp": st.column_config.TextColumn("Menu Grp", width="small"),
            "prog_id": st.column_config.TextColumn("Prog ID", width="small"),
            "app_code": st.column_config.TextColumn("App Code", width="small"),
            "children_count": st.column_config.NumberColumn("Children", width="small"),
            "is_active": st.column_config.CheckboxColumn("Active", width="small"),
        },
    )

    # ─── INLINE CRUD FORM ───
    st.markdown('<div class="section-title">✏️ Edit Record</div>', unsafe_allow_html=True)

    edit_idx = st.number_input(
        "Pilih nomor record untuk edit (# dari tabel di atas)",
        min_value=1, max_value=len(records), value=1, step=1, key="up_edit_idx",
    )
    idx = edit_idx - 1
    rec = records[idx]

    with st.form("edit_upload_form"):
        # Row 0: identitas modul — prog_id & app_code bisa dikoreksi manual di sini
        r0a, r0b, r0c = st.columns(3)
        with r0a:
            new_progid = st.text_input(
                "Prog ID ⚠️",
                value=rec["prog_id"],
                help="Kunci utama dictionary. Harus sesuai key outer di PHP (bukan classin di api_pointer).",
            )
        with r0b:
            new_appcode = st.text_input(
                "App Code",
                value=rec.get("app_code") or "",
                help="Diambil otomatis dari mn_para_menu by prog_id. Koreksi di sini jika salah.",
            )
        with r0c:
            new_menugrp = st.text_input(
                "Menu Grp",
                value=rec.get("menu_grp") or "",
                help="Modul induk/router. Otomatis dari nama file. Kosongkan untuk modul tanpa sub-modul.",
            )

        c1, c2, c3 = st.columns(3)
        with c1:
            new_field = st.text_input("Field JSON", value=rec["field_json"])
        with c2:
            new_type = st.selectbox("Type", ["single", "array", "computed"], index=["single", "array", "computed"].index(rec["type"]))
        with c3:
            new_active = st.checkbox("Active", value=rec.get("is_active", True))

        c4, c5 = st.columns(2)
        with c4:
            new_label = st.text_input("Label", value=rec["label"])
        with c5:
            new_api = st.text_input("API Pointer", value=rec.get("api_pointer", ""))

        c6, c7 = st.columns(2)
        with c6:
            new_path = st.text_input("Path", value=rec.get("path", ""))
        with c7:
            new_othcol = st.text_input("Other Column", value=rec.get("other_column", "") or "")

        new_sort = st.number_input("Sort Order", value=rec.get("sort_order", 0))

        if new_type == "computed":
            cc1, cc2, cc3 = st.columns(3)
            with cc1:
                new_comp_op = st.text_input("Operation", value=rec.get("comp_operation", "") or "")
            with cc2:
                new_comp_src = st.text_input("Source Array", value=rec.get("comp_source", "") or "")
            with cc3:
                new_comp_form = st.text_input("Formula", value=rec.get("comp_formula", "") or "")
        else:
            new_comp_op = rec.get("comp_operation")
            new_comp_src = rec.get("comp_source")
            new_comp_form = rec.get("comp_formula")

        submitted = st.form_submit_button("💾 Simpan Perubahan", use_container_width=True)
        if submitted:
            rec["prog_id"] = new_progid
            rec["app_code"] = new_appcode or None
            rec["menu_grp"] = new_menugrp or None
            rec["field_json"] = new_field
            rec["type"] = new_type
            rec["label"] = new_label
            rec["is_active"] = new_active
            rec["api_pointer"] = new_api
            rec["path"] = new_path
            rec["other_column"] = new_othcol
            rec["sort_order"] = new_sort
            rec["comp_operation"] = new_comp_op
            rec["comp_source"] = new_comp_src
            rec["comp_formula"] = new_comp_form
            st.session_state["upload_records"] = records
            st.success(f"✅ Record #{edit_idx} updated.")
            st.rerun()

    # ─── ARRAY CHILDREN POPUP ───
    if rec["type"] == "array" and rec.get("children"):
        with st.expander(f"📋 Array Children — {rec['field_json']} ({len(rec['children'])} kolom)", expanded=False):
            child_display = []
            for ci, ch in enumerate(rec["children"]):
                child_display.append({
                    "#": ci + 1,
                    "col_key": ch["col_key"],
                    "col_label": ch["col_label"],
                    "col_path": ch.get("col_path", ""),
                    "sort_order": ch.get("sort_order", 0),
                    "is_active": ch.get("is_active", True),
                })
            st.dataframe(pd.DataFrame(child_display), use_container_width=True, hide_index=True)

            st.markdown("**Edit Child:**")
            ch_idx = st.number_input("Child #", min_value=1, max_value=len(rec["children"]), value=1, key="ch_edit_idx")
            ch = rec["children"][ch_idx - 1]
            with st.form("edit_child_form"):
                ec1, ec2 = st.columns(2)
                with ec1:
                    ck = st.text_input("Col Key", value=ch["col_key"], key="ch_ck")
                with ec2:
                    cl = st.text_input("Col Label", value=ch["col_label"], key="ch_cl")
                ec3, ec4 = st.columns(2)
                with ec3:
                    cp = st.text_input("Col Path", value=ch.get("col_path", ""), key="ch_cp")
                with ec4:
                    ca = st.checkbox("Active", value=ch.get("is_active", True), key="ch_ca")
                if st.form_submit_button("💾 Update Child", use_container_width=True):
                    ch["col_key"] = ck
                    ch["col_label"] = cl
                    ch["col_path"] = cp
                    ch["is_active"] = ca
                    st.session_state["upload_records"] = records
                    st.success(f"✅ Child #{ch_idx} updated.")
                    st.rerun()

    # ─── ACTION BUTTONS ───
    st.markdown('<div class="section-title">🚀 Actions</div>', unsafe_allow_html=True)
    b1, b2, b3 = st.columns(3)

    with b1:
        if st.button("🗄️ Post to Database", use_container_width=True, type="primary"):
            ok, fail = 0, 0
            for r in records:
                mid = insert_master_record(r)
                if mid:
                    ok += 1
                    for ch in r.get("children", []):
                        insert_child_record(mid, ch)
                else:
                    fail += 1
            if fail == 0:
                st.success(f"✅ Berhasil insert {ok} record ke database.")
            else:
                st.warning(f"⚠️ {ok} berhasil, {fail} gagal. Cek error di atas.")

    with b2:
        insert_sql = generate_insert_sql(records)
        st.download_button(
            "📝 Download INSERT SQL",
            data=insert_sql,
            file_name="dictionary_insert.sql",
            mime="text/sql",
            use_container_width=True,
        )

    with b3:
        update_sql = generate_update_sql(records)
        st.download_button(
            "📝 Download UPDATE SQL",
            data=update_sql,
            file_name="dictionary_update.sql",
            mime="text/sql",
            use_container_width=True,
        )

    # SQL preview
    with st.expander("👁️ Preview INSERT SQL"):
        st.code(generate_insert_sql(records), language="sql")
    with st.expander("👁️ Preview UPDATE SQL"):
        st.code(generate_update_sql(records), language="sql")


# ══════════════════════════════════════════════════════════════
#  TAB 2 — CRUD MANAGEMENT WITH ROLE POLICY
# ══════════════════════════════════════════════════════════════
def render_tab_crud():
    # ─── POLICY BANNER ───
    st.markdown(
        '<div class="info-card">'
        '<b>🎯Policy — Static Dictionary</b><br>'
        'File dictionary adalah representasi struktur data dari kode backend (PHP). '
        'Setiap field, path, dan API pointer <b>harus sesuai</b> dengan implementasi backend yang sudah dibuat oleh Developer.<br><br>'
        '<b>Alur kerja:</b><br>'
        '1. <b>Developer</b> membuat/mengubah endpoint atau struktur data di backend<br>'
        '2. Developer mendaftarkan field baru di sini — mengisi <code>field_json</code>, <code>path</code>, '
        '<code>api_pointer</code>, <code>other_column</code>, dan <code>prog_id</code><br>'
        '3. <b>SA / BA / Implementor</b> hanya boleh mengubah <code>label</code> (nama tampilan) '
        'dan <code>is_active</code> (status aktif/nonaktif)<br><br>'
        '⚠️ <i>Penambahan field baru tanpa validasi Developer dapat menyebabkan error '
        'karena tidak ada endpoint backend yang sesuai.</i>'
        '</div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-title">🔐 Role & Module Selection</div>', unsafe_allow_html=True)

    para_menu = fetch_para_menu()

    # Role selector
    c_role, c_mod = st.columns([1, 1])
    with c_role:
        role = st.selectbox(
            "👤 Login sebagai", ROLE_OPTIONS, key="crud_role",
            help="Developer: full akses CRUD semua field. SA/BA/Implementor: hanya bisa edit label dan is_active.",
        )
    is_dev = role == "Developer"

    with c_mod:
        has_sub = st.toggle(
            "Modul punya Sub-Modul?", value=True, key="crud_hassub",
            help="Aktifkan jika modul menggunakan router dengan classin (contoh: LNMA0003 punya sub-modul LNTB0018, LNTB0019, dst). "
                 "Nonaktifkan jika modul berdiri sendiri tanpa sub-modul (contoh: DPMA0003).",
        )

    # ─── MENU_GRP / PROG_ID / APPCODE ───
    st.markdown('<div class="section-title">📂Modul</div>', unsafe_allow_html=True)

    col_mg, col_pi, col_ac = st.columns(3)

    # Prepare lookup data
    menu_grps = []
    if not para_menu.empty:
        mg_raw = para_menu["menugrp"].dropna().unique().tolist()
        menu_grps = sorted(set(mg_raw))

    with col_mg:
        if has_sub:
            sel_mg = st.selectbox(
                "Menu Group",
                [""] + menu_grps,
                key="crud_mg",
                help="Kode modul induk (router). Data diambil dari tabel mn_para_menu. "
                     "Contoh: LNMA0003 = Persetujuan Pemeliharaan Rekening Pinjaman.",
            )
        else:
            sel_mg = None
            st.text_input(
                "Menu Group", value="(disabled — non sub-modul)", disabled=True,
                help="Non sub-modul: menu_grp dikosongkan (NULL). Modul langsung diidentifikasi via Prog ID.",
            )

    # Filter prog_ids
    if has_sub and sel_mg and not para_menu.empty:
        prog_opts = sorted(para_menu[para_menu["menugrp"] == sel_mg]["progid"].unique().tolist())
    elif not has_sub and not para_menu.empty:
        all_progs = sorted(para_menu["progid"].dropna().unique().tolist())
        prog_opts = all_progs
    else:
        prog_opts = []

    with col_pi:
        if has_sub:
            sel_pi = st.selectbox(
                "Prog ID", [""] + prog_opts, key="crud_pi",
                help="Kode sub-modul/tab, di-filter berdasarkan Menu Group yang dipilih. "
                     "Contoh: LNTB0019 = Data Rekening di bawah LNMA0003.",
            )
        else:
            sel_pi = st.selectbox(
                "Prog ID", [""] + prog_opts, key="crud_pi_nosub",
                help="Kode modul utama (tanpa filter menu group). "
                     "Contoh: DPMA0003 = Approval Deposito.",
            )

    # Filter appcode
    if not para_menu.empty and sel_pi:
        ac_mask = para_menu["progid"] == sel_pi
        if has_sub and sel_mg:
            ac_mask = ac_mask & (para_menu["menugrp"] == sel_mg)
        ac_opts = sorted(para_menu[ac_mask]["appcode"].dropna().unique().tolist())
    else:
        ac_opts = []

    with col_ac:
        sel_ac = st.selectbox(
            "App Code", [""] + ac_opts, key="crud_ac",
            help="Kode aplikasi dari mn_para_menu, otomatis di-filter berdasarkan Menu Group & Prog ID.",
        )

    # ─── DATA GRID ───
    st.markdown('<div class="section-title">Data Dictionary</div>', unsafe_allow_html=True)

    filters = {}
    if sel_mg:
        filters["menu_grp"] = sel_mg
    if sel_pi:
        filters["prog_id"] = sel_pi

    if not sel_pi:
        st.info("Pilih Prog ID untuk menampilkan data dictionary.")
        existing = pd.DataFrame()
    else:
        existing = fetch_master(filters)

    if not existing.empty:
        disp_cols = ["id", "prog_id", "field_json", "label", "type", "api_pointer", "path",
                     "other_column", "sort_order", "is_active"]
        avail = [c for c in disp_cols if c in existing.columns]
        st.dataframe(
            existing[avail],
            use_container_width=True,
            hide_index=True,
            height=min(400, 38 * len(existing) + 40),
            column_config={
                "id": st.column_config.NumberColumn(width="small"),
                "is_active": st.column_config.CheckboxColumn("Active", width="small"),
                "sort_order": st.column_config.NumberColumn("Sort", width="small"),
            },
        )
    elif sel_pi:
        st.info("Belum ada data dictionary untuk modul ini.")

    # ─── CRUD FORM ───
    st.markdown('<div class="section-title">Form Input</div>', unsafe_allow_html=True)

    if not is_dev:
        st.markdown(
            '<div class="info-card info-card-warn">'
            f'⚠️ Role <b>{role}</b> hanya bisa <b>edit label</b> dan <b>is_active</b>. '
            'Untuk tambah data baru, gunakan role <b>Developer</b>.'
            '</div>',
            unsafe_allow_html=True,
        )

    # Mode: Create / Edit
    crud_mode = st.radio(
        "Mode",
        ["➕ Create New" if is_dev else "➕ Create New (🔒 Dev Only)", "✏️ Edit Existing", "🗑️ Delete"],
        horizontal=True,
        key="crud_mode",
    )

    # ── EDIT MODE ──
    if "Edit" in crud_mode:
        if existing.empty:
            st.info("Tidak ada data untuk di-edit.")
            return

        edit_id = st.selectbox(
            "Pilih record",
            existing["id"].tolist(),
            format_func=lambda x: f"#{x} — {existing[existing['id']==x].iloc[0]['field_json']} ({existing[existing['id']==x].iloc[0]['label']})",
            key="crud_edit_id",
        )
        rec = existing[existing["id"] == edit_id].iloc[0].to_dict()

        with st.form("crud_edit_form"):
            st.markdown(f"**Editing:** `{rec['field_json']}` (ID: {rec['id']})")

            e1, e2 = st.columns(2)
            with e1:
                new_label = st.text_input(
                    "Label", value=rec.get("label", ""),
                    help="Nama tampilan field di aplikasi. Boleh diubah oleh semua role.",
                )
            with e2:
                new_active = st.checkbox(
                    "Active", value=bool(rec.get("is_active", True)),
                    help="Nonaktifkan untuk menyembunyikan field dari tampilan tanpa menghapus datanya.",
                )

            if is_dev:
                e3, e4 = st.columns(2)
                with e3:
                    new_field = st.text_input(
                        "Field JSON", value=rec.get("field_json", ""),
                        help="Key unik field di dictionary. Harus sama persis dengan key di kode backend PHP.",
                    )
                with e4:
                    new_type = st.selectbox(
                        "Type", ["single", "array", "computed"],
                        index=["single", "array", "computed"].index(rec.get("type", "single")),
                        help="single = field tunggal. array = data tabel/grid (perlu children). computed = hasil kalkulasi dari field lain.",
                    )

                e5, e6 = st.columns(2)
                with e5:
                    new_api = st.text_input(
                        "API Pointer", value=rec.get("api_pointer", "") or "",
                        help="Endpoint backend yang dipakai untuk mengambil data field ini. Contoh: methods=get_data&classin=LNTB0019.",
                    )
                with e6:
                    new_path = st.text_input(
                        "Path", value=rec.get("path", "") or "",
                        help="Lokasi data di response JSON backend. Contoh: ln_mast.other_column.account_number. Harus sesuai struktur backend.",
                    )

                e7, e8 = st.columns(2)
                with e7:
                    new_othcol = st.text_input(
                        "Other Column", value=rec.get("other_column", "") or "",
                        help="Nama kolom spesifik di dalam jsonB other_column. Otomatis ter-extract dari path jika formatnya table.other_column.field_name.",
                    )
                with e8:
                    new_sort = st.number_input(
                        "Sort Order", value=int(rec.get("sort_order", 0)),
                        help="Urutan tampilan field di UI. Angka kecil tampil duluan.",
                    )

                if new_type == "computed":
                    ec1, ec2, ec3 = st.columns(3)
                    with ec1:
                        new_comp_op = st.text_input(
                            "Operation", value=rec.get("comp_operation", "") or "",
                            help="Jenis operasi: sum, diff, count_where, sum_where.",
                        )
                    with ec2:
                        new_comp_src = st.text_input(
                            "Comp Source", value=rec.get("comp_source", "") or "",
                            help="Sumber data untuk kalkulasi. Contoh: LNTB0021.grid atau LNTB0019.",
                        )
                    with ec3:
                        new_comp_form = st.text_input(
                            "Comp Formula", value=rec.get("comp_formula", "") or "",
                            help="Rumus kalkulasi. Contoh: angpokok + angbunga atau prcpl_instl.",
                        )

            if st.form_submit_button("💾 Update", use_container_width=True, type="primary"):
                upd = {"label": new_label, "is_active": new_active}
                if is_dev:
                    upd.update({
                        "field_json": new_field,
                        "type": new_type,
                        "api_pointer": new_api or None,
                        "path": new_path or None,
                        "other_column": new_othcol or None,
                        "sort_order": new_sort,
                    })
                    if new_type == "computed":
                        upd["comp_operation"] = new_comp_op or None
                        upd["comp_source"] = new_comp_src or None
                        upd["comp_formula"] = new_comp_form or None
                update_master_record(edit_id, upd)
                st.success("✅ Record updated!")
                st.rerun()

        # children editor for array type
        if rec.get("type") == "array":
            _render_children_editor(edit_id, rec["field_json"], is_dev)

    # ── DELETE MODE ──
    elif "Delete" in crud_mode:
        if not is_dev:
            st.warning("🔒 Hanya Developer yang bisa menghapus data.")
            return
        if existing.empty:
            st.info("Tidak ada data untuk dihapus.")
            return

        del_id = st.selectbox(
            "Pilih record untuk dihapus",
            existing["id"].tolist(),
            format_func=lambda x: f"#{x} — {existing[existing['id']==x].iloc[0]['field_json']}",
            key="crud_del_id",
        )
        rec = existing[existing["id"] == del_id].iloc[0]
        st.warning(f"⚠️ Akan menghapus: **{rec['field_json']}** ({rec['label']}) — ID #{del_id}")
        if st.button("🗑️ Confirm Delete", type="primary"):
            delete_master_record(del_id)
            st.success("✅ Deleted!")
            st.rerun()

    # ── CREATE MODE ──
    elif "Create" in crud_mode:
        if not is_dev:
            st.warning("🔒 Hanya Developer yang bisa menambah data baru.")
            return
        if not sel_pi:
            st.info("Pilih Prog ID terlebih dahulu.")
            return

        # ===== API POINTER & CLASSIN - DI LUAR FORM (BIAR INTERAKTIF) =====
        st.markdown("**API Pointer:**")
        
        _AP_TEMPLATES_RAW = [
            ("methods=get_data&classin=",   True),
            ("type=get_owner_dan_rekening",  False),
            ("methods=getRow",               False),
            ("methods=getData",              False),
            ("methods=cf_mast&classin=",     True),
            ("methods=searchPersetujuan",    False),
            ("Buat method baru (custom)",    None),
        ]
        _AP_LABELS = [
            x[0] + ("..." if x[1] else "") if x[1] is not None else "Buat method baru (custom)"
            for x in _AP_TEMPLATES_RAW
        ]

        ap_choice = st.selectbox(
            "Template API Pointer", _AP_LABELS, key="cr_ap_tmpl",
            help="Pilih template endpoint. Template yang berakhiran '...' butuh nilai classin.",
        )

        chosen_idx = _AP_LABELS.index(ap_choice)
        chosen_raw, chosen_needs_classin = _AP_TEMPLATES_RAW[chosen_idx]
        is_custom_method = (chosen_needs_classin is None)

        api_val = ""
        needs_classin = False

        if is_custom_method:
            api_val = st.text_input(
                "Custom API Pointer",
                key="cr_ap_custom",
                placeholder="contoh: methods=myMethod&classin=XXTB0001",
                help="Ketik pointer lengkap. Jika mengandung 'classin=' diakhiri nilai, tidak perlu ada pilihan prog_id di bawah.",
            )
            if "classin=" in api_val.lower() and api_val.lower().rstrip().endswith("classin="):
                needs_classin = True
        elif chosen_needs_classin:
            needs_classin = True
            api_val = chosen_raw

        if needs_classin:
            st.markdown(
                '<div class="info-card" style="padding:8px 12px; margin:4px 0 8px 0; font-size:0.88rem;">'
                '💡 Classin bisa diisi <b>bebas</b> — tidak harus prog_id dari menu group aktif. '
                'Contoh LNMA0025: <code>classin=LNMA0025B</code> sementara prog_id = <code>LNMA0020B</code>.'
                '</div>',
                unsafe_allow_html=True,
            )

            # RADIO BUTTON - DI LUAR FORM, BISA INTERAKTIF
            classin_mode = st.radio(
                "Mode classin",
                ["✏️ Ketik bebas", "📋 Pilih dari Menu Group aktif"],
                horizontal=True,
                key="cr_classin_mode",
                help="'Ketik bebas': isi classin apa saja, bebas. 'Pilih dari Menu Group aktif': dropdown prog_id yang terdaftar di menu group yang sedang dipilih.",
            )

            if classin_mode == "📋 Pilih dari Menu Group aktif":
                all_progids_in_mg = prog_opts if prog_opts else (
                    sorted(para_menu["progid"].dropna().unique().tolist())
                    if not para_menu.empty else []
                )
                classin_val = st.selectbox(
                    "Classin — Pilih dari Menu Group aktif",
                    [""] + all_progids_in_mg,
                    key="cr_classin_pick",
                    help="Pilih prog_id yang terdaftar di menu group yang sedang dipilih.",
                )
            else:
                classin_val = st.text_input(
                    "Classin — ketik bebas",
                    key="cr_classin_free",
                    placeholder="contoh: LNMA0025B",
                    help="Ketik nilai classin secara bebas — boleh berbeda dengan prog_id record ini.",
                )

            if classin_val:
                if not is_custom_method:
                    api_val = chosen_raw + classin_val
                else:
                    if api_val.lower().rstrip().endswith("classin="):
                        api_val = api_val.rstrip() + classin_val

        st.text_input(
            "API Pointer (final)", 
            value=api_val, 
            disabled=True, 
            key="cr_ap_final",
            help="Nilai akhir yang akan disimpan ke database."
        )

        # ===== FORM MULAI =====
        with st.form("crud_create_form"):
            st.markdown("**Field Baru:**")

            n1, n2, n3 = st.columns(3)
            with n1:
                new_field = st.text_input(
                    "Field JSON *", key="cr_field",
                    help="Key unik field ini di dictionary. Harus sama persis dengan key yang didefinisikan di kode backend PHP.",
                )
            with n2:
                new_label = st.text_input(
                    "Label *", key="cr_label",
                    help="Nama tampilan yang akan terlihat oleh user di aplikasi. Boleh diubah kemudian oleh SA/BA/Implementor.",
                )
            with n3:
                new_type = st.selectbox(
                    "Type *", ["single", "array", "computed"], key="cr_type",
                    help="single = field tunggal dari API. array = data tabel/grid (perlu definisi children/kolom). computed = field hasil kalkulasi dari field lain, tidak langsung dari API.",
                )

            n4, n5, n6 = st.columns(3)
            with n4:
                new_path = st.text_input(
                    "Path", key="cr_path",
                    help="Lokasi data di response JSON backend. Contoh: ln_mast.other_column.account_number. Harus sesuai dengan struktur response yang dibuat Developer.",
                )
            with n5:
                new_othcol = st.text_input(
                    "Other Column", key="cr_othcol",
                    help="Nama kolom spesifik di dalam jsonB other_column. Otomatis ter-extract dari path jika formatnya table.other_column.field_name.",
                )
            with n6:
                new_sort = st.number_input(
                    "Sort Order", value=0, key="cr_sort",
                    help="Urutan tampilan field di UI. Angka kecil tampil duluan.",
                )

            if new_type == "computed":
                cc1, cc2, cc3 = st.columns(3)
                with cc1:
                    new_cop = st.text_input(
                        "Operation", key="cr_cop",
                        help="Jenis operasi kalkulasi: sum, diff, count_where, sum_where.",
                    )
                with cc2:
                    new_csrc = st.text_input(
                        "Comp Source", key="cr_csrc",
                        help="Sumber array/field untuk kalkulasi. Contoh: LNTB0021.grid atau LNTB0019.",
                    )
                with cc3:
                    new_cform = st.text_input(
                        "Comp Formula", key="cr_cform",
                        help="Rumus kalkulasi. Contoh: angpokok + angbunga atau prcpl_instl.",
                    )
            else:
                new_cop = None
                new_csrc = None
                new_cform = None

            new_active = st.checkbox("Active", value=True, key="cr_active")

            submitted = st.form_submit_button("Create Record", use_container_width=True, type="primary")

        if submitted:
            if not new_field or not new_label:
                st.error("Field JSON dan Label wajib diisi!")
            else:
                rec = {
                    "menu_grp": sel_mg if has_sub else None,
                    "prog_id": sel_pi,
                    "app_code": sel_ac or None,
                    "field_json": new_field,
                    "label": new_label,
                    "type": new_type,
                    "api_pointer": api_val or None,
                    "path": new_path or None,
                    "other_column": new_othcol or None,
                    "comp_operation": new_cop,
                    "comp_source": new_csrc,
                    "comp_formula": new_cform,
                    "comp_filter": None,
                    "sort_order": new_sort,
                    "is_active": new_active,
                }
                mid = insert_master_record(rec)
                if mid:
                    st.success(f"✅ Record created (ID: {mid})")
                    if new_type == "array":
                        st.session_state["new_array_parent_id"] = mid
                        st.session_state["new_array_field"] = new_field
                    st.rerun()

        # 🔥 PINDAHKAN KESINI - DI LUAR if submitted
        # ── ARRAY CHILD POPUP after create ──
        if st.session_state.get("new_array_parent_id"):
            _render_children_creator(
                st.session_state["new_array_parent_id"],
                st.session_state.get("new_array_field", ""),
            )


def _render_children_editor(parent_id, field_name, is_dev):
    """Editor for array children (inside expander = popup-like)."""
    with st.expander(f"📋 Array Children — {field_name}", expanded=True):
        children_df = fetch_children(parent_id)

        if not children_df.empty:
            st.dataframe(
                children_df[["id", "col_key", "col_label", "col_path", "sort_order", "is_active"]],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "id": st.column_config.NumberColumn(width="small"),
                    "is_active": st.column_config.CheckboxColumn("Active", width="small"),
                },
            )

            ch_edit_id = st.selectbox(
                "Edit child",
                children_df["id"].tolist(),
                format_func=lambda x: f"#{x} — {children_df[children_df['id']==x].iloc[0]['col_key']}",
                key=f"ch_ed_{parent_id}",
            )
            ch_rec = children_df[children_df["id"] == ch_edit_id].iloc[0]

            with st.form(f"ch_edit_{parent_id}"):
                ce1, ce2 = st.columns(2)
                with ce1:
                    ch_label = st.text_input(
                        "Col Label", value=ch_rec["col_label"], key=f"chel_{parent_id}",
                        help="Nama tampilan kolom di grid/tabel. Boleh diubah oleh semua role.",
                    )
                with ce2:
                    ch_active = st.checkbox(
                        "Active", value=bool(ch_rec["is_active"]), key=f"chea_{parent_id}",
                        help="Nonaktifkan untuk menyembunyikan kolom dari tampilan.",
                    )

                if is_dev:
                    ce3, ce4 = st.columns(2)
                    with ce3:
                        ch_key = st.text_input(
                            "Col Key", value=ch_rec["col_key"], key=f"chek_{parent_id}",
                            help="Key kolom di row_template backend. Harus sesuai kode PHP.",
                        )
                    with ce4:
                        ch_path = st.text_input(
                            "Col Path", value=ch_rec.get("col_path", "") or "", key=f"chep_{parent_id}",
                            help="Path relatif kolom di dalam item array.",
                        )
                    ch_sort = st.number_input(
                        "Sort", value=int(ch_rec.get("sort_order", 0)), key=f"ches_{parent_id}",
                        help="Urutan kolom di tabel.",
                    )

                if st.form_submit_button("Update Child", use_container_width=True):
                    upd = {"col_label": ch_label, "is_active": ch_active}
                    if is_dev:
                        upd["col_key"] = ch_key
                        upd["col_path"] = ch_path
                        upd["sort_order"] = ch_sort
                    update_child_record(ch_edit_id, upd)
                    st.success("✅ Child updated!")
                    st.rerun()

            if is_dev:
                if st.button(f"🗑️ Delete Child #{ch_edit_id}", key=f"chdel_{parent_id}"):
                    delete_child_record(ch_edit_id)
                    st.success("✅ Child deleted!")
                    st.rerun()
        else:
            st.info("Belum ada child rows.")

        # add new child
        if is_dev:
            st.markdown("---")
            st.markdown("**➕ Tambah Child Baru:**")
            with st.form(f"ch_add_{parent_id}"):
                ac1, ac2, ac3 = st.columns(3)
                with ac1:
                    add_ck = st.text_input(
                        "Col Key *", key=f"chak_{parent_id}",
                        help="Key kolom di row_template backend PHP.",
                    )
                with ac2:
                    add_cl = st.text_input(
                        "Col Label *", key=f"chal_{parent_id}",
                        help="Nama tampilan kolom.",
                    )
                with ac3:
                    add_cp = st.text_input(
                        "Col Path", key=f"chap_{parent_id}",
                        help="Path relatif kolom di dalam item array.",
                    )
                ac4, ac5 = st.columns(2)
                with ac4:
                    add_cs = st.number_input("Sort Order", value=0, key=f"chas_{parent_id}")
                with ac5:
                    add_ca = st.checkbox("Active", value=True, key=f"chaa_{parent_id}")
                if st.form_submit_button("➕ Add Child", use_container_width=True):
                    if not add_ck or not add_cl:
                        st.error("Col Key dan Col Label wajib diisi!")
                    else:
                        insert_child_record(parent_id, {
                            "col_key": add_ck,
                            "col_label": add_cl,
                            "col_path": add_cp or "",
                            "sort_order": add_cs,
                            "is_active": add_ca,
                        })
                        st.success("✅ Child added!")
                        st.rerun()


def _render_children_creator(parent_id, field_name):
    """Popup-like creator for children right after array parent is created."""
    with st.expander(f"📋 Tambah Children untuk `{field_name}` (ID: {parent_id})", expanded=True):
        st.markdown(
            '<div class="info-card">'
            'Field baru bertipe <b>array</b>. Tambahkan kolom-kolom (children) di bawah ini. '
            'Setiap kolom harus sesuai dengan <code>row_template</code> di kode backend.'
            '</div>',
            unsafe_allow_html=True,
        )
        children_df = fetch_children(parent_id)
        if not children_df.empty:
            st.dataframe(
                children_df[["id", "col_key", "col_label", "col_path", "sort_order"]],
                use_container_width=True,
                hide_index=True,
            )

        with st.form(f"ch_create_{parent_id}"):
            cc1, cc2, cc3 = st.columns(3)
            with cc1:
                ck = st.text_input(
                    "Col Key *", key=f"chck_{parent_id}",
                    help="Key kolom sesuai row_template di backend PHP.",
                )
            with cc2:
                cl = st.text_input(
                    "Col Label *", key=f"chcl_{parent_id}",
                    help="Nama tampilan kolom di grid/tabel.",
                )
            with cc3:
                cp = st.text_input(
                    "Col Path", key=f"chcp_{parent_id}",
                    help="Path relatif kolom di dalam item array.",
                )
            cs = st.number_input("Sort Order", value=0, key=f"chcs_{parent_id}")
            b1, b2 = st.columns(2)
            with b1:
                if st.form_submit_button("➕ Add Child", use_container_width=True):
                    if not ck or not cl:
                        st.error("Wajib diisi!")
                    else:
                        insert_child_record(parent_id, {
                            "col_key": ck,
                            "col_label": cl,
                            "col_path": cp or "",
                            "sort_order": cs,
                            "is_active": True,
                        })
                        st.success("✅ Added!")
                        st.rerun()
        if st.button("✅ Selesai tambah children", key=f"ch_done_{parent_id}"):
            del st.session_state["new_array_parent_id"]
            if "new_array_field" in st.session_state:
                del st.session_state["new_array_field"]
            st.rerun()


# ══════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════
import base64

def get_image_base64(image_path):
    """Convert image to base64 string"""
    try:
        with open(image_path, "rb") as img_file:
            return base64.b64encode(img_file.read()).decode()
    except FileNotFoundError:
        return None

def main():
    st.set_page_config(
        page_title="Dictionary Manager",
        page_icon="📖",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    # Convert image to base64
    img_base64 = get_image_base64("sinergi.png")
    
    if img_base64:
        # header dengan gambar base64
        st.markdown(
            f"""
            <div style="display:flex; align-items:center; gap:12px; margin-bottom:4px; padding-top:1rem;">
                <img src="data:image/png;base64,{img_base64}" 
                     style="width:300px; height:80px; object-fit:contain;" />
                <div>
                    <h2 style="margin:0; padding:0;">Dictionary Manager For Config Komponen M-Approval Mobile Apps</h2>
                    <p style="margin:0; color:#6b7280; font-size:0.9rem;">
                        Kelola <code>mn_dictionary_master</code> &
                        <code>mn_dictionary_master_child</code>
                    </p>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        # Fallback jika gambar tidak ditemukan
        st.warning("Gambar sinergi.png tidak ditemukan, menggunakan icon default")
        st.markdown(
            """
            <div style="display:flex; align-items:center; gap:12px; margin-bottom:4px; padding-top:1rem;">
                <span style="font-size:2rem;">📖</span>
                <div>
                    <h2 style="margin:0; padding:0;">Dictionary Manager</h2>
                    <p style="margin:0; color:#6b7280; font-size:0.9rem;">
                        Kelola <code>mn_dictionary_master</code> &
                        <code>mn_dictionary_master_child</code>
                    </p>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # DB status
    conn = _fresh_conn()
    if conn:
        st.sidebar.success("🟢 Database Connected")
        conn.close()
    else:
        st.sidebar.error("🔴 Database Offline")

    st.sidebar.markdown("---")
    st.sidebar.markdown("**DB Config**")
    st.sidebar.code(f"Host: {DB_CONFIG['host']}\nDB: {DB_CONFIG['database']}\nPort: {DB_CONFIG['port']}")

    tab1, tab2 = st.tabs(["📤 Upload Dictionary", "Master Dictionary Management"])

    with tab1:
        render_tab_upload()
    with tab2:
        render_tab_crud()


if __name__ == "__main__":
    main()
