"""Run the real HTTPS remote in phone and tablet browser contexts."""
import argparse
from datetime import datetime, timedelta, timezone
import ipaddress
from pathlib import Path
import tempfile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from playwright.sync_api import expect, sync_playwright

from integration_core import CommandQueue
from remote_control import PreviewRemote


def verify(browser_path):
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    subject=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"Pulse remote test")])
    now=datetime.now(timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1))
          .not_valid_after(now+timedelta(hours=1))
          .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.IPv4Address("127.0.0.1"))]),False)
          .sign(key,hashes.SHA256()))
    queue=CommandQueue()
    remote=PreviewRemote(queue)
    clock=[100]
    remote.state.clock=lambda:clock[0]
    remote.state.update(True,{"Head 1":None})
    if remote.server is not None:
        raise AssertionError("Browser remote started without opt-in")
    with tempfile.TemporaryDirectory() as directory, sync_playwright() as playwright:
        cert_path,key_path=Path(directory)/"cert.pem",Path(directory)/"key.pem"
        cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                               serialization.NoEncryption()))
        host,port=remote.start("127.0.0.1",0,cert_path,key_path)
        url=f"https://{host}:{port}"
        try:
            browser=playwright.chromium.launch(executable_path=browser_path)
            phone=browser.new_context(**playwright.devices["iPhone SE"],ignore_https_errors=True)
            tablet=browser.new_context(**playwright.devices["iPad Mini"],ignore_https_errors=True)
            phone_page=phone.new_page()
            tablet_page=tablet.new_page()
            for page in (phone_page,tablet_page):
                page.goto(url)
                expect(page.get_by_role("button",name="Pair",exact=True)).to_be_visible()
                if page.evaluate("document.documentElement.scrollWidth > window.innerWidth"):
                    raise AssertionError("Remote overflows viewport")

            def pair(page,code):
                page.get_by_label("Pairing code").fill(code)
                page.get_by_role("button",name="Pair",exact=True).click()

            expired=remote.state.invite("Viewer")
            clock[0]+=121
            pair(phone_page,expired)
            expect(phone_page.get_by_role("status")).to_contain_text("expired")
            pair(phone_page,remote.state.invite("Operator"))
            expect(phone_page.get_by_role("button",name="GO",exact=True)).to_be_visible()
            expect(phone_page.get_by_role("button",name="Blackout",exact=True)).to_be_hidden()
            phone_page.reload()
            expect(phone_page.get_by_role("button",name="GO",exact=True)).to_be_visible()
            token=phone_page.evaluate("sessionStorage.getItem('pulse-preview-pairing')")
            rejected=phone.request.post(url+"/api/action",data={"action":"blackout"},
                                        headers={"Authorization":"Bearer "+token})
            if rejected.status!=403:
                raise AssertionError("Operator could send blackout")
            phone_page.get_by_role("button",name="GO",exact=True).click()
            expect(phone_page.get_by_role("status")).to_contain_text("fixtures")
            pair(tablet_page,remote.state.invite("Operator + blackout"))
            with tablet_page.expect_response(lambda response:response.url.endswith("/api/action")) as result:
                tablet_page.get_by_role("button",name="Blackout",exact=True).click()
            if result.value.status!=202:
                raise AssertionError("Authorized blackout was not queued")
            tablet_token=tablet_page.evaluate("sessionStorage.getItem('pulse-preview-pairing')")
            actions=[action for action,_ in queue.drain()]
            if actions!=["cue","blackout"]:
                raise AssertionError(f"Unexpected preview command queue {actions}")
            remote.state.revoke()
            for page,session in ((phone_page,token),(tablet_page,tablet_token)):
                response=page.request.get(url+"/api/status",headers={"Authorization":"Bearer "+session})
                if response.status!=401:
                    raise AssertionError("Revoked session remained authorized")
                page.reload()
                expect(page.get_by_role("button",name="Pair",exact=True)).to_be_visible()
                expect(page.get_by_role("button",name="GO",exact=True)).to_be_hidden()
            pair(tablet_page,remote.state.invite("Viewer"))
            expect(tablet_page.get_by_role("status")).to_contain_text("fixtures")
            expect(tablet_page.get_by_role("button",name="Blackout",exact=True)).to_be_hidden()
            browser.close()
        finally:
            remote.stop()
    print("Phone and tablet browser verification passed: expiry, reload, permissions, blackout and revocation")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--browser-path")
    verify(parser.parse_args().browser_path)
