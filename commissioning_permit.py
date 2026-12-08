"""Offline, machine-trusted engineering pre-test authorization."""
import base64
from datetime import datetime, timezone
import json

from production_preview import OutputPlan, PatchEntry


def machine_review_key():
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\PulseLightingPro",
                        access=winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as key:
        value,_=winreg.QueryValueEx(key,"EngineeringReviewPublicKey")
    return bytes.fromhex(value)


def verify_permit(raw,key,*,now=None):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    if len(raw)>65536:
        raise ValueError("Engineering permit is too large")
    try:
        envelope=json.loads(raw)
        payload=base64.b64decode(envelope["payload"],validate=True)
        signature=base64.b64decode(envelope["signature"],validate=True)
        Ed25519PublicKey.from_public_bytes(key).verify(signature,payload)
        scope=json.loads(payload)
        expires=datetime.fromisoformat(scope["expires"])
        now=now or datetime.now(timezone.utc)
        if expires.tzinfo is None or not 0<(expires-now).total_seconds()<=86400:
            raise ValueError("Permit must expire within 24 hours")
        if scope["kind"] not in ("single-fixture","read-only-rdm"):
            raise ValueError("Only isolated engineering scopes are supported")
        if any(not isinstance(scope.get(name),str) or not scope[name].strip()
               for name in ("review_id","case_serial","usb_serial","isolation_evidence")):
            raise ValueError("Permit must identify the adapter and the isolation review")
        if len(scope["case_serial"])!=8 or not scope["case_serial"].isascii() or not scope["case_serial"].isdigit():
            raise ValueError("Expected an eight-digit ENTTEC case serial")
        if scope["kind"]=="single-fixture":
            for name in ("chart_evidence","safe_state_evidence"):
                if not isinstance(scope.get(name),str) or not scope[name].strip():
                    raise ValueError("Documented chart and safe-state review are required")
            entry=PatchEntry(**scope["fixture"])
            OutputPlan([entry])
            from commissioning import MANUAL_ATTRIBUTES
            ranges=scope["attribute_ranges"]
            if not isinstance(ranges,dict) or not ranges or set(ranges)-MANUAL_ATTRIBUTES:
                raise ValueError("Permit must list individually reviewed manual attributes")
            for name,bounds in ranges.items():
                if (not isinstance(bounds,list) or len(bounds)!=2 or
                        any(type(bound) is not int for bound in bounds) or bounds[0]>bounds[1]):
                    raise ValueError("Invalid reviewed attribute range")
                for bound in bounds:
                    OutputPlan([entry]).encode({entry.name:{name:bound}})
        return scope
    except (KeyError,TypeError,InvalidSignature) as exc:
        raise ValueError("Invalid engineering permit or reviewer signature") from exc
