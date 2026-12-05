"""Verify the optional adapter with a trusted, temporary loopback certificate."""
from datetime import datetime, timedelta, timezone
import ipaddress,json,ssl,tempfile
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from websockets.sync.client import connect
from websockets.exceptions import InvalidStatus
from integration_core import CommandQueue
from remote_control import PreviewRemote

def verify():
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"Pulse test")])
    now=datetime.now(timezone.utc)
    cert=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(minutes=5)).add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.IPv4Address("127.0.0.1"))]),False).sign(key,hashes.SHA256())
    with tempfile.TemporaryDirectory() as d:
        pem,secret=Path(d)/"c.pem",Path(d)/"k.pem"
        pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        secret.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        q=CommandQueue()
        remote=PreviewRemote(q)
        remote.start("127.0.0.1",0,pem,secret)
        try:
            port=remote.start_websocket(0)
            url=f"wss://127.0.0.1:{port}/api/preview"
            ctx=ssl.create_default_context(cafile=str(pem))
            try:
                with connect(url,ssl=ctx,proxy=None,open_timeout=3,close_timeout=1): pass
                raise AssertionError("Accepted unauthenticated handshake")
            except InvalidStatus as e:
                assert e.response.status_code==401
            token,_=remote.state.pair(remote.state.invite("Operator"))
            with connect(url,ssl=ctx,proxy=None,open_timeout=3,close_timeout=1,additional_headers={"Authorization":"Bearer "+token}) as ws:
                def send(payload):
                    ws.send(json.dumps(payload))
                    return json.loads(ws.recv(timeout=3))
                assert send({"type":"status"})["status"]==200
                assert send({"type":"action","action":"blackout","args":{}})["status"]==403
                assert send({"type":"action","action":"master","args":{"value":40}})["status"]==202
                assert list(q.drain())==[("master",{"value":40})]
                remote.state.revoke()
                assert send({"type":"status"})["status"]==401
        finally:
            remote.stop()
    print("TLS WebSocket loopback handshake, permission, queue and revocation passed")
    

if __name__=="__main__":
    verify()
