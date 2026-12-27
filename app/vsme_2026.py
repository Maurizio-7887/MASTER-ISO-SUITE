"""Registro VSME 2026: accesso Direzione, evidenze, bozza stampabile; dati storici intatti."""
from datetime import date
import secrets
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from flask_login import login_required
from .extensions import db
from .models import Vsme2026Dossier, Vsme2026Entry, VsmeIndicator
from .vsme import owner_only
from .vsme_2026_schema import (VERSION, SOURCE, TITLES, BY_KEY, selected_fields,
                              validate, parse_number, reconciliation)

vsme_2026_bp = Blueprint("vsme_2026", __name__, url_prefix="/vsme/v2026")

def _year(year):
    if not 2026 <= year <= 2100:
        abort(404)
    return year

def _token():
    if "_vsme_2026_csrf" not in session:
        session["_vsme_2026_csrf"] = secrets.token_urlsafe(32)
    return session["_vsme_2026_csrf"]

def _check_token():
    expected = session.get("_vsme_2026_csrf", "")
    supplied = request.form.get("csrf_token", "")
    if not expected or not secrets.compare_digest(expected, supplied):
        abort(400, "Sessione scaduta: ricarica la pagina.")

def _dossier(year, create=False):
    row = db.session.get(Vsme2026Dossier, year)
    if row is None and create:
        row = Vsme2026Dossier(year=year, option="A")
        db.session.add(row)
        db.session.flush()
    return row

def _entries(year):
    return {r.field_key:r for r in Vsme2026Entry.query.filter_by(year=year).all()}

def _count(entries):
    row = entries.get("employees")
    if row and row.status == "reviewed" and row.evidence:
        try:
            n = parse_number(row.value)
            return n if n >= 0 else None
        except ValueError:
            pass
    return None

def _view(year):
    dossier = _dossier(year)
    option = dossier.option if dossier else "A"
    entries = _entries(year)
    count = _count(entries)
    groups = {}
    verified = {}
    reviewed, omitted = 0, 0
    for field in selected_fields(option):
        row = entries.get(field.key)
        problem = None
        state = row.status if row else "draft"
        if row:
            try:
                validate(field, state, row.value, row.evidence, row.notes, count)
            except ValueError as exc:
                problem = str(exc)
                state = "draft"
        if state == "reviewed":
            verified[field.key] = row.value
            reviewed += 1
        elif state == "not_applicable":
            omitted += 1
        groups.setdefault(field.module, []).append(dict(field=field, row=row, state=state, problem=problem))
    alerts = reconciliation(verified)
    total = sum(len(rows) for rows in groups.values())
    return dict(year=year, option=option, groups=groups, titles=TITLES, source=SOURCE,
                version=VERSION, reviewed=reviewed, omitted=omitted, total=total,
                pending=total-reviewed-omitted, alerts=alerts,
                legacy_count=VsmeIndicator.query.filter_by(year=year).count())

@vsme_2026_bp.get("/")
@login_required
def index():
    owner_only()
    year = _year(request.args.get("anno", type=int) or max(2026, date.today().year))
    return render_template("vsme_2026/index.html", csrf_token=_token(), **_view(year))

@vsme_2026_bp.post("/<int:year>/opzione")
@login_required
def option(year):
    owner_only()
    _year(year)
    _check_token()
    value = request.form.get("option")
    if value not in ("A", "B"):
        abort(400)
    row = _dossier(year, create=True)
    row.option = value
    db.session.commit()
    flash("Opzione salvata. I dati del modulo completo restano conservati anche quando non selezionato.", "success")
    return redirect(url_for("vsme_2026.index", anno=year))

@vsme_2026_bp.post("/<int:year>/voce/<key>")
@login_required
def save(year, key):
    owner_only()
    _year(year)
    _check_token()
    dossier = _dossier(year)
    option = dossier.option if dossier else "A"
    field = BY_KEY.get(key)
    if field is None or field not in selected_fields(option):
        abort(404)
    status = request.form.get("status", "draft")
    value = request.form.get("value", "").strip()
    evidence = request.form.get("evidence", "").strip()
    notes = request.form.get("notes", "").strip()
    if any(len(x)>4000 for x in (value,evidence,notes)):
        abort(400, "Testo troppo lungo.")
    try:
        validate(field, status, value, evidence, notes, _count(_entries(year)))
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("vsme_2026.index", anno=year, _anchor=key))
    _dossier(year, create=True)
    row = db.session.get(Vsme2026Entry, (year,key))
    if row is None:
        row = Vsme2026Entry(year=year, field_key=key)
        db.session.add(row)
    row.value, row.evidence, row.notes, row.status = value, evidence, notes, status
    db.session.commit()
    flash("Voce salvata.", "success")
    return redirect(url_for("vsme_2026.index", anno=year, _anchor=key))

@vsme_2026_bp.get("/<int:year>/relazione")
@login_required
def report(year):
    owner_only()
    _year(year)
    return render_template("vsme_2026/report.html", **_view(year))
