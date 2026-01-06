import base64
import json

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.padding import OAEP, MGF1
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def _b64decode(data: str) -> bytes:
    return base64.b64decode(data)


def _b64encode(data: bytes) -> str:
    return base64.b64encode(data).decode("utf-8")


def load_private_key(pem_bytes: bytes, passphrase: str | None = None):
    password = passphrase.encode("utf-8") if passphrase else None
    return serialization.load_pem_private_key(pem_bytes, password=password)


def decrypt_request(
    encrypted_flow_data_b64: str,
    encrypted_aes_key_b64: str,
    initial_vector_b64: str,
    private_key_pem: bytes,
    passphrase: str | None = None,
) -> tuple[dict, bytes, bytes]:
    private_key = load_private_key(private_key_pem, passphrase)
    encrypted_aes_key = _b64decode(encrypted_aes_key_b64)
    aes_key = private_key.decrypt(
        encrypted_aes_key,
        OAEP(
            mgf=MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )
    iv = _b64decode(initial_vector_b64)
    encrypted_flow_data = _b64decode(encrypted_flow_data_b64)
    decryptor = AESGCM(aes_key)
    decrypted = decryptor.decrypt(iv, encrypted_flow_data, None)
    payload = json.loads(decrypted.decode("utf-8"))
    return payload, aes_key, iv


def encrypt_response(response_payload: dict, aes_key: bytes, iv: bytes) -> str:
    plaintext = json.dumps(response_payload).encode("utf-8")
    encryptor = AESGCM(aes_key)
    encrypted = encryptor.encrypt(iv, plaintext, None)
    return _b64encode(encrypted)
