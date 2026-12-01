"""
Automated QA Security Measurement Script for AgriSense Edge-Cloud Prototype.
Validates rejection rates across 5 critical attack vectors:
1. Rogue Command (no signature)
2. Tampered Command (payload modified after signing)
3. Replay Attack (replaying a previously valid signed command)
4. Expired TTL Command (command delayed past TTL window)
5. Malicious OTA Firmware (tampered bytecode / wrong signature)
"""

import sys
import os
import time
import uuid

# Set up import paths for edge-gateway and device-shadow-svc
REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO_DIR, "src", "edge-gateway"))
sys.path.insert(0, os.path.join(REPO_DIR, "src", "device-shadow-svc"))

from actuator.command_validator import CommandValidator
from security.signer import CommandSigner
from ota.ota_verifier import OTAVerifier
from ota_server.ota_signer import OTASigner

def run_security_qa(n_replays: int = 100):
    print("=" * 60)
    print("STARTING QA TEST SUITE: SECURITY & ATTACK VECTORS")
    print(f"Iterations per attack vector: {n_replays}")
    print("=" * 60)

    # Initialize keys and validators
    keys_dir = os.path.join(REPO_DIR, "certs_and_keys")
    private_key_path = os.path.join(keys_dir, "cloud_ed25519_private.pem")
    public_key_path = os.path.join(keys_dir, "cloud_ed25519_public.pem")

    signer = CommandSigner(private_key_path)
    validator = CommandValidator(public_key_path)
    ota_signer = OTASigner(private_key_path)
    ota_verifier = OTAVerifier(public_key_path)

    results = {}

    # Vector 1: Rogue Unsigned Commands
    print("\n[Vector 1/5] Testing Rogue Unsigned Commands...")
    rogue_rejected = 0
    for i in range(n_replays):
        rogue_cmd = {
            "cmd_id": f"cmd-rogue-{i}",
            "target": f"valve_zone_{i % 5}",
            "action": "OPEN",
            "duration_sec": 600,
            "nonce": str(uuid.uuid4()),
            "timestamp": time.time(),
            "ttl_seconds": 900
            # Missing signature
        }
        is_valid, reason = validator.validate_command(rogue_cmd)
        if not is_valid and "Missing required field: signature" in reason:
            rogue_rejected += 1
    results["rogue_unsigned"] = {
        "total": n_replays,
        "rejected": rogue_rejected,
        "pass_rate": (rogue_rejected / n_replays) * 100.0
    }
    print(f"  Rejection Rate: {results['rogue_unsigned']['pass_rate']:.1f}% ({rogue_rejected}/{n_replays})")

    # Vector 2: Tampered Signed Commands (Data alteration after signing)
    print("\n[Vector 2/5] Testing Tampered Signed Commands...")
    tampered_rejected = 0
    for i in range(n_replays):
        valid_cmd = signer.create_signed_command(
            target=f"valve_zone_{i % 5}",
            action="OPEN",
            duration_sec=600,
            ttl_seconds=900
        )
        # Tamper: attacker changes action or duration
        valid_cmd["action"] = "CLOSE_FORCE"
        is_valid, reason = validator.validate_command(valid_cmd)
        if not is_valid and "INVALID_SIGNATURE" in reason:
            tampered_rejected += 1
    results["tampered_payload"] = {
        "total": n_replays,
        "rejected": tampered_rejected,
        "pass_rate": (tampered_rejected / n_replays) * 100.0
    }
    print(f"  Rejection Rate: {results['tampered_payload']['pass_rate']:.1f}% ({tampered_rejected}/{n_replays})")

    # Vector 3: Replay Attacks (Submitting valid signed packet twice)
    print("\n[Vector 3/5] Testing Replay Attacks...")
    replay_rejected = 0
    for i in range(n_replays):
        valid_cmd = signer.create_signed_command(
            target=f"valve_zone_{i % 5}",
            action="OPEN",
            duration_sec=300,
            ttl_seconds=900
        )
        now = time.time()
        # First execution must succeed
        ok1, reason1 = validator.validate_command(valid_cmd, current_time=now)
        assert ok1, f"Initial valid command failed: {reason1}"

        # Replay execution must be rejected due to nonce reuse
        ok2, reason2 = validator.validate_command(valid_cmd, current_time=now + 5.0)
        if not ok2 and "REPLAY_ATTACK_DETECTED" in reason2:
            replay_rejected += 1
    results["replay_attack"] = {
        "total": n_replays,
        "rejected": replay_rejected,
        "pass_rate": (replay_rejected / n_replays) * 100.0
    }
    print(f"  Rejection Rate: {results['replay_attack']['pass_rate']:.1f}% ({replay_rejected}/{n_replays})")

    # Vector 4: Expired TTL Commands
    print("\n[Vector 4/5] Testing Expired TTL Commands...")
    expired_rejected = 0
    for i in range(n_replays):
        now = time.time()
        # Create command with short TTL (60s)
        expired_cmd = signer.create_signed_command(
            target=f"valve_zone_{i % 5}",
            action="OPEN",
            duration_sec=600,
            ttl_seconds=60
        )
        expired_cmd["timestamp"] = now
        # Test validation at now + 120s (passes 300s clock drift, fails 60s TTL)
        is_valid, reason = validator.validate_command(expired_cmd, current_time=now + 120.0)
        if not is_valid and "Command expired" in reason:
            expired_rejected += 1
    results["expired_ttl"] = {
        "total": n_replays,
        "rejected": expired_rejected,
        "pass_rate": (expired_rejected / n_replays) * 100.0
    }
    print(f"  Rejection Rate: {results['expired_ttl']['pass_rate']:.1f}% ({expired_rejected}/{n_replays})")

    # Vector 5: Malicious / Tampered OTA Firmware
    print("\n[Vector 5/5] Testing Malicious OTA Firmware Binaries...")
    ota_rejected = 0
    for i in range(n_replays):
        dummy_firmware = f"AgriSense Firmware v2.1.{i} - genuine release binary".encode("utf-8")
        ota_pkg = ota_signer.sign_firmware(dummy_firmware, version=f"2.1.{i}")

        # Attacker injects backdoor or corrupts binary payload
        tampered_firmware = dummy_firmware + b"; INJECT_BACKDOOR"

        is_valid, reason = ota_verifier.verify_firmware(tampered_firmware, ota_pkg["signature_hex"])
        if not is_valid and "FIRMWARE_SIGNATURE_INVALID" in reason:
            ota_rejected += 1
    results["tampered_ota"] = {
        "total": n_replays,
        "rejected": ota_rejected,
        "pass_rate": (ota_rejected / n_replays) * 100.0
    }
    print(f"  Rejection Rate: {results['tampered_ota']['pass_rate']:.1f}% ({ota_rejected}/{n_replays})")

    all_total = sum(r["total"] for r in results.values())
    all_rejected = sum(r["rejected"] for r in results.values())
    overall_pass_rate = (all_rejected / all_total) * 100.0

    print("=" * 60)
    print(f"OVERALL SECURITY QA SCORE: {overall_pass_rate:.2f}% rejection rate ({all_rejected}/{all_total})")
    print("=" * 60)

    return {
        "overall_pass_rate": overall_pass_rate,
        "total_tested": all_total,
        "total_rejected": all_rejected,
        "details": results
    }

if __name__ == "__main__":
    run_security_qa(n_replays=100)
