"""
Sinh cặp khóa Ed25519 cho AgriSense Cloud & Gateway
- Private Key: Lưu tại Cloud (device-shadow-svc) để ký lệnh điều khiển van và ký firmware OTA.
- Public Key: Lưu tại Edge Gateway để xác minh chữ ký lệnh điều khiển và firmware OTA.
- Per-Device Tokens: Cấp phát token định danh cho các sensor node.
"""
import os
import json
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

KEY_DIR = os.path.dirname(os.path.abspath(__file__))

def generate_ed25519_keypair():
    private_key = ed25519.Ed25519PrivateKey.generate()
    public_key = private_key.public_key()

    # Lưu Private Key dưới dạng PEM (PKCS8)
    priv_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    priv_path = os.path.join(KEY_DIR, "cloud_ed25519_private.pem")
    with open(priv_path, "wb") as f:
        f.write(priv_bytes)

    # Lưu Public Key dưới dạng PEM (SubjectPublicKeyInfo)
    pub_bytes = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )
    pub_path = os.path.join(KEY_DIR, "cloud_ed25519_public.pem")
    with open(pub_path, "wb") as f:
        f.write(pub_bytes)

    print(f"[OK] Đã sinh cặp khóa Ed25519:")
    print(f"  - Private Key: {priv_path}")
    print(f"  - Public Key:  {pub_path}")

    # Sinh danh sách per-device credentials cho 1.000 cảm biến
    device_creds = {}
    for i in range(1, 1051):
        dev_id = f"sensor_{i:04d}"
        device_creds[dev_id] = {
            "token": f"tok_sec_{dev_id}_{hex(i*31337)[2:]}",
            "vendor": "vendor_b" if i > 1000 else "vendor_a",
            "zone": f"Zone_{(i % 4) + 1}"
        }

    creds_path = os.path.join(KEY_DIR, "device_credentials.json")
    with open(creds_path, "w", encoding="utf-8") as f:
        json.dump(device_creds, f, indent=2)
    print(f"[OK] Đã sinh {len(device_creds)} per-device credentials tại: {creds_path}")

if __name__ == "__main__":
    generate_ed25519_keypair()
