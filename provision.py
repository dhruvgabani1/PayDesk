import base64, json, sys
from argon2 import PasswordHasher


def hashes(codes):
    return {
        role.upper() + "_HASH": base64.b64encode(
            PasswordHasher().hash(code).encode()
        ).decode()
        for role, code in codes.items()
    }


if __name__ == "__main__":
    print(json.dumps(hashes(json.load(sys.stdin))))
