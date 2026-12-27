"""Pilot security regressions: signed scope, replay, isolated app instances and storage."""
from datetime import date
import secrets
import time

import pytest
from werkzeug.test import Client
from werkzeug.wrappers import Response

from app.extensions import db
from app.models import Vsme2026Dossier, Vsme2026Entry
from app.training_gateway import TrainingGateway, COOKIE
from app.training_tokens import sign, verify_launch, verify_grant, grant, TokenError
from app.training_store import LaunchStore, ReplayError, CapacityError

LAUNCH_KEY=b"a"*32
SESSION_KEY=b"b"*32
ISO="https://iso.test"
ACADEMY="https://academy.test"

def claims(subject="1",now=None):
    now=int(time.time()) if now is None else now
    return dict(iss="masterledger-academy",aud="master-iso-training",course="global-quality-integrated",
                sub=subject,iat=now,exp=now+120,until=now+1800,jti=secrets.token_hex(16))

def token(c):
    return sign(c,LAUNCH_KEY,b"academy-iso-launch-v1")

def launch(client,c):
    return client.post("/launch",base_url=ISO,data={"token":token(c)},headers={"Origin":ACADEMY})

def test_scope_expiry_and_signature():
    c=claims(now=10000)
    t=token(c)
    assert verify_launch(t,LAUNCH_KEY,10000)==c
    for changes in ({"aud":"else"},{"course":"tesoreria"},{"exp":10000},{"until":12000},{"sub":"../1"}):
        with pytest.raises(TokenError):
            verify_launch(token({**c,**changes}),LAUNCH_KEY,10000)
    with pytest.raises(TokenError):
        verify_launch(t,b"x"*32,10000)
    with pytest.raises(TokenError):
        verify_launch(t,LAUNCH_KEY,10120)
    g=grant("a"*32,10100,SESSION_KEY)
    assert verify_grant(g,"a"*32,SESSION_KEY,10000)["until"]==10100
    with pytest.raises(TokenError):
        verify_grant(g,"b"*32,SESSION_KEY,10000)
    with pytest.raises(TokenError):
        verify_grant(g,"a"*32,SESSION_KEY,10100)

def test_replay_and_capacity_persistent(tmp_path):
    path=tmp_path/"control.sqlite"
    store=LaunchStore(path,2)
    a=claims("1",10000)
    t1=store.consume(a,10000)
    with pytest.raises(ReplayError):
        LaunchStore(path,2).consume(a,10001)
    assert store.consume(claims("1",10001),10001)==t1
    t2=store.consume(claims("2",10001),10001)
    assert t1!=t2 and store.known(t1) and store.known(t2)
    with pytest.raises(CapacityError):
        store.consume(claims("3",10001),10001)

def test_sandbox_http_and_data_isolation(tmp_path):
    gateway=TrainingGateway(tmp_path/"pilot",LAUNCH_KEY,SESSION_KEY,ISO,ACADEMY,2)
    one=Client(gateway,Response)
    two=Client(gateway,Response)
    c=claims("100")
    assert one.post("/launch",base_url=ISO,data={"token":token(c)}).status_code==403
    response=launch(one,c)
    assert response.status_code==303
    path1=response.headers["Location"].rstrip("/")
    assert "Secure" in response.headers["Set-Cookie"] and "HttpOnly" in response.headers["Set-Cookie"]
    assert launch(one,c).status_code==403
    r=one.get(path1+"/cruscotto",base_url=ISO)
    assert r.status_code==200 and "ACME Saldature" in r.get_data(as_text=True)
    path2=launch(two,claims("200")).headers["Location"].rstrip("/")
    assert path1!=path2
    assert two.get(path2+"/cruscotto",base_url=ISO).status_code==200
    assert two.get(path1+"/cruscotto",base_url=ISO).status_code==403
    # Anche un grant valido per B, copiato esplicitamente nel path di A, deve essere rifiutato.
    bgrant=two.get_cookie(COOKIE,domain="iso.test",path=path2).value
    two.set_cookie(COOKIE,bgrant,domain="iso.test",path=path1,secure=True)
    assert two.get(path1+"/cruscotto",base_url=ISO).status_code==403
    assert one.post(path1+"/auth/logout",base_url=ISO,headers={"Origin":ACADEMY}).status_code==403
    a=gateway.tenant_app(path1.split("/")[-1])
    b=gateway.tenant_app(path2.split("/")[-1])
    assert a.config["SQLALCHEMY_DATABASE_URI"]!=b.config["SQLALCHEMY_DATABASE_URI"]
    assert a.config["UPLOAD_FOLDER"]!=b.config["UPLOAD_FOLDER"]
    with a.app_context():
        db.session.add(Vsme2026Dossier(year=2026,option="A"))
        db.session.flush()
        db.session.add(Vsme2026Entry(year=2026,field_key="assets",value="90123456",evidence="A",status="reviewed"))
        db.session.commit()
    with b.app_context():
        assert db.session.get(Vsme2026Entry,(2026,"assets")) is None
    assert one.get(path1+"/vsme/v2026/2026/relazione",base_url=ISO).status_code==200
    assert b"90123456" in one.get(path1+"/vsme/v2026/2026/relazione",base_url=ISO).data
    assert b"90123456" not in two.get(path2+"/vsme/v2026/2026/relazione",base_url=ISO).data
    # La factory isolata aperta direttamente, senza gateway, non concede accesso.
    assert a.test_client().get("/cruscotto").status_code==403
    assert one.post(path1+"/auth/logout",base_url=ISO,headers={"Origin":ISO}).status_code==303
    assert one.get(path1+"/cruscotto",base_url=ISO).status_code==403


def test_railway_healthcheck_host_is_only_allowed_for_health(tmp_path):
    gateway = TrainingGateway(tmp_path / "pilot", LAUNCH_KEY, SESSION_KEY, ISO, ACADEMY, 2)
    c = Client(gateway, Response)
    rh = "http://healthcheck.railway.app"
    assert c.get("/health", base_url=rh).status_code == 200
    assert c.get("/health", base_url=ISO).status_code == 200
    assert c.get("/health", base_url="https://untrusted.test").status_code == 400
    assert c.post("/launch", base_url=rh, data={"token": token(claims())},
                  headers={"Origin": ACADEMY}).status_code == 400
    assert c.get("/s/" + "a" * 32 + "/cruscotto", base_url=rh).status_code == 400
    assert c.post("/health", base_url=rh).status_code == 400
