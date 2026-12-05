"""Sign a completed pre-test review using the engineer's existing Ed25519 key."""
import argparse
import base64
import json
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from commissioning_permit import verify_permit


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("review",type=Path)
    parser.add_argument("private_key",type=Path)
    parser.add_argument("permit",type=Path)
    args=parser.parse_args()
    key=serialization.load_pem_private_key(args.private_key.read_bytes(),password=None)
    if not isinstance(key,Ed25519PrivateKey):
        parser.error("Use an existing Ed25519 engineering review key")
    payload=args.review.read_bytes()
    raw=json.dumps({"payload":base64.b64encode(payload).decode(),
                    "signature":base64.b64encode(key.sign(payload)).decode()}).encode()
    public=key.public_key().public_bytes_raw()
    verify_permit(raw,public)
    with args.permit.open("xb") as output:
        output.write(raw)
    print(f"Reviewer public key for machine trust: {public.hex()}")


if __name__=="__main__":
    main()
