"""MASTER ISO SUITE — qualità ISO 9001, innovazione ISO 56000, ambiente ISO 14001,
salute e sicurezza ISO 45001, responsabilità sociale SA8000 e sostenibilità VSME, per PMI manifatturiere.

Applicazione dimostrativa e didattica: i dati di partenza sono di un'azienda
simulata (ACME Saldature Srl). Con DEMO_DATA=0 parte vuota per l'uso reale.
"""
import os

from flask import Flask, redirect, render_template, url_for
from flask_login import current_user, login_required

from .config import Config
from .extensions import db, login_manager


def create_app(config=Config):
    app = Flask(__name__)
    app.config.from_object(config)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Accedi con il tuo PIN per continuare."
    login_manager.login_message_category = "error"

    from . import models  # noqa: F401 - registra i modelli
    from .auth.routes import auth_bp
    from .documents import documents_bp
    from .innovazione import innovazione_bp
    from .innovation_lab import innovation_lab_bp
    from .quality_objectives import quality_objectives_bp
    from .risorse import risorse_bp
    from .sgq import sgq_bp
    from .sistemi import sistemi_bp
    from .vsme import vsme_bp
    from .vsme_report import vsme_report_bp
    from .vsme_2026 import vsme_2026_bp
    for bp in (auth_bp, documents_bp, innovazione_bp, innovation_lab_bp, quality_objectives_bp, risorse_bp, sgq_bp, sistemi_bp, vsme_bp, vsme_report_bp, vsme_2026_bp):
        app.register_blueprint(bp)

    if app.config.get("TRAINING_TENANT"):
        from flask import abort, request
        from flask_login import login_user
        from .models import User
        from pathlib import Path

        @app.before_request
        def _training_access():
            if request.environ.get("iso.training.tenant") != app.config["TRAINING_TENANT"]:
                abort(403)
            # Niente PIN dimostrativi, niente chiamate AI esterne dal pilota.
            if request.endpoint == "auth.login":
                return redirect(url_for("home"))
            if request.endpoint and "genera_bozza" in request.endpoint:
                abort(403, "Generazione AI esterna non attiva nel pilota.")
            # I documenti di testo sono consentiti; i parser di file binari
            # e la relativa scansione saranno collaudati prima di abilitarli.
            if request.method == "POST" and request.mimetype == "multipart/form-data":
                for _, uploaded in request.files.items(multi=True):
                    if uploaded.filename and Path(uploaded.filename).suffix.lower() not in (".txt", ".csv"):
                        abort(415, "Nel pilota sono ammessi allegati TXT e CSV.")
            if not current_user.is_authenticated or not current_user.is_owner:
                owner = User.query.filter_by(role="owner",active=True).order_by(User.id).first()
                if not owner:
                    abort(403)
                login_user(owner,remember=False)

    @app.context_processor
    def _azienda():
        return {"RAGIONE_SOCIALE": app.config["RAGIONE_SOCIALE"]}

    @app.route("/")
    def home():
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))
        if not current_user.is_owner:
            return redirect(url_for("documents.index"))
        return redirect(url_for("launchpad"))

    @app.route("/cruscotto")
    @login_required
    def launchpad():
        from datetime import date
        from .innovazione import indicatori
        from .models import AuditPlanItem, CalibrationDevice, NonConformity8D, QualityObjective, QualityRisk
        oggi = date.today()
        numeri = {
            "nc_aperte": NonConformity8D.query.filter_by(status="aperta").count(),
            "audit_da_fare": AuditPlanItem.query.filter_by(year=oggi.year, status="pianificata").count(),
            "tarature_scadute": sum(1 for d in CalibrationDevice.query.all()
                                    if getattr(d, "next_due", None) and d.next_due < oggi),
            "obiettivi": QualityObjective.query.filter_by(year=oggi.year).count(),
            "rischi_aperti": QualityRisk.query.filter_by(status="aperto").count(),
            "anno": oggi.year,
        }
        from .sistemi import sintesi
        return render_template("launchpad.html", n=numeri, k=indicatori(oggi.year),
                               sist={c: sintesi(c) for c in ("iso14001", "iso45001", "sa8000")})

    with app.app_context():
        db.create_all()
        if app.config.get("DEMO_DATA"):
            from .seed_demo import carica_demo
            carica_demo()
    return app
