"""Registro versionato: copertura codici, permessi, prove, opzioni e conservazione dei dati."""
import re
from datetime import date

import pytest
from app import create_app
from app.extensions import db
from app.models import VsmeIndicator, Vsme2026Entry
from app.vsme_2026_schema import FIELDS, BY_KEY, selected_fields, validate, reconciliation
from test_suite import TestConfig, _login

@pytest.fixture()
def client():
    app = create_app(TestConfig)
    with app.app_context(), app.test_client() as c:
        yield c

def _token(c):
    r = c.get("/vsme/v2026/?anno=2026")
    assert r.status_code == 200
    return re.search(r'name="csrf_token" value="([^"]+)"', r.get_data(as_text=True)).group(1)

def _save(c, key, token, status="reviewed", value="10", evidence="Documento 1", notes=""):
    return c.post(f"/vsme/v2026/2026/voce/{key}", data=dict(csrf_token=token,status=status,
                 value=value,evidence=evidence,notes=notes))

def test_schema_and_controls():
    assert len(BY_KEY)==len(FIELDS)
    assert {f.module for f in selected_fields("A")} == {f"B{i}" for i in range(1,12)}
    assert {f.module for f in selected_fields("B")} == {f"B{i}" for i in range(1,12)} | {f"C{i}" for i in range(1,10)}
    assert BY_KEY["convictions"].module == "B11"
    assert BY_KEY["staff_turnover"].module == "C5"
    assert BY_KEY["energy_total"].unit == "MWh"
    with pytest.raises(ValueError):
        validate(BY_KEY["energy_total"],"reviewed","-1","bolletta","")
    with pytest.raises(ValueError):
        validate(BY_KEY["assets"],"reviewed","100","","")
    with pytest.raises(ValueError):
        validate(BY_KEY["employees"],"not_applicable","","","motivo")
    with pytest.raises(ValueError):
        validate(BY_KEY["energy_total"],"not_applicable","","","motivo",11)
    validate(BY_KEY["energy_total"],"not_applicable","","","motivo",10)
    validate(BY_KEY["pay_gap"],"reviewed","-150","fonte","")
    assert len(reconciliation({"waste_total":"5","waste_hazardous":"2","waste_nonhazardous":"2"})) == 1
    assert not reconciliation({"waste_total":"5","waste_hazardous":"2"})
    assert not reconciliation({"waste_total":"5","waste_hazardous":"2","waste_nonhazardous":"3"})

def test_director_only_and_csrf(client):
    assert client.get("/vsme/v2026/").status_code == 302
    _login(client,"1234")
    assert client.get("/vsme/v2026/").status_code == 403
    assert client.get("/vsme/v2026/2026/relazione").status_code == 403
    assert _save(client,"assets","bad").status_code == 403
    client.post("/auth/logout")
    _login(client)
    assert _save(client,"assets","bad").status_code == 400
    assert client.get("/vsme/v2026/?anno=2024").status_code == 404

def test_option_and_data_preservation(client):
    _login(client)
    client.get("/vsme/?anno=2026")
    old = VsmeIndicator.query.filter_by(year=2026,module_code="B12").first()
    old.value="storico 2024"; old.status="completato"; db.session.commit()
    token=_token(client)
    assert _save(client,"assets",token,value="1234,56").status_code==302
    assert db.session.get(Vsme2026Entry,(2026,"assets")).value=="1234,56"
    _save(client,"assets",token,value="999",evidence="")
    assert db.session.get(Vsme2026Entry,(2026,"assets")).value=="1234,56"
    assert _save(client,"board_gender",token,value="2/3").status_code==404
    assert client.post("/vsme/v2026/2026/opzione",data={"csrf_token":token,"option":"B"}).status_code==302
    assert _save(client,"board_gender",token,value="2/3").status_code==302
    assert "C9" in client.get("/vsme/v2026/2026/relazione").get_data(as_text=True)
    client.post("/vsme/v2026/2026/opzione",data={"csrf_token":token,"option":"A"})
    assert "C9" not in client.get("/vsme/v2026/2026/relazione").get_data(as_text=True)
    assert db.session.get(Vsme2026Entry,(2026,"board_gender")).value=="2/3"
    assert old.value=="storico 2024" and old.module_code=="B12"
    assert "VSME ESRS COMPLIANT" not in client.get("/vsme/allegato/2026").get_data(as_text=True)
    assert db.session.get(Vsme2026Entry,(2027,"assets")) is None

def test_exemptions_rechecked_when_employee_count_changes(client):
    _login(client)
    token=_token(client)
    _save(client,"employees",token,value="10")
    _save(client,"energy_total",token,status="not_applicable",value="",evidence="",notes="Dimensione documentata")
    assert db.session.get(Vsme2026Entry,(2026,"energy_total")).status=="not_applicable"
    _save(client,"employees",token,value="11")
    assert "L'esenzione dimensionale" in client.get("/vsme/v2026/2026/relazione").get_data(as_text=True).replace("&#39;","'")
