"""Generate a deterministic, large multi-language project for scanner stress tests.

The corpus is intentionally synthetic: it exercises C/C++ parsing, nested
namespaces, templates, conditional compilation, comments/strings decoys, Python
imports, dependency manifests and the discovery boundary for languages that the
v1.0 engine does not analyse (Java/Go/Rust/JavaScript/TypeScript).

It is not a benchmark of real-world code quality and must not be presented as a
real OSS pilot. Generated files are written outside the repository by default.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

CPP_COUNT = 400
CPP_HEADER_COUNT = 100
C_COUNT = 200
C_HEADER_COUNT = 100
PYTHON_COUNT = 100
OTHER_COUNT = 50  # each for Java, Go and Rust
FRONTEND_COUNT = 25  # each for JavaScript and TypeScript


CPP_TEMPLATE = """\
#include <openssl/evp.h>
#include <openssl/rand.h>
#include <gmssl/sm3.h>
#include <cstddef>
#include <vector>

namespace cc::mod_{module:02d}::layer_{layer:02d} {{

template <typename Byte>
class DigestService_{index:03d} {{
 public:
  static int run(const Byte* data, std::size_t len, Byte* out) {{
    EVP_MD_CTX* ctx = EVP_MD_CTX_new();
    unsigned int out_len = 0;
    EVP_DigestInit_ex(ctx, EVP_sha256(), nullptr);
    EVP_DigestUpdate(ctx, data, len);
    EVP_DigestFinal_ex(ctx, out, &out_len);
    unsigned char nonce[16];
    RAND_bytes(nonce, sizeof(nonce));
    // Decoy in a comment: MD5_Init(&legacy);
    const char* note = "SHA1_Update(ctx, data, len);";
    (void)note;
#if 0
    MD5_Init(&legacy);
#endif
    EVP_MD_CTX_free(ctx);
    return static_cast<int>(out_len);
  }}
}};

}}  // namespace cc::mod_{module:02d}::layer_{layer:02d}
"""

CPP_HEADER_TEMPLATE = """\
#pragma once

#include <openssl/evp.h>
#include <cstddef>

namespace cc::headers {{
inline int sign_{index:03d}(EVP_PKEY_CTX* pkey_ctx, EVP_MD_CTX* md_ctx,
                         unsigned char* signature, std::size_t* signature_len) {{
  EVP_DigestSignInit(md_ctx, &pkey_ctx, EVP_sha256(), nullptr, nullptr);
  return EVP_DigestSignFinal(md_ctx, signature, signature_len);
}}
}}  // namespace cc::headers
"""

C_TEMPLATE = """\
#include <openssl/hmac.h>
#include <gmssl/sm4.h>
#include <stddef.h>

int mac_{index:03d}(const unsigned char* key, int key_len,
                    const unsigned char* data, size_t data_len,
                    unsigned char* output) {{
    unsigned int output_len = 0;
    HMAC_CTX* ctx = HMAC_CTX_new();
    HMAC_Init_ex(ctx, key, key_len, EVP_sha256(), NULL);
    HMAC_Update(ctx, data, data_len);
    HMAC_Final(ctx, output, &output_len);
    sm4_key_t sm4_key;
    sm4_set_encrypt_key(&sm4_key, key);
    sm4_encrypt(&sm4_key, data, output);
    /* Decoy in a comment: SHA1_Init(&sha); */
#if 0
    SHA1_Init(&sha);
#endif
    HMAC_CTX_free(ctx);
    return (int)output_len;
}}
"""

C_HEADER_TEMPLATE = """\
#ifndef CC_LEGACY_{index:03d}_H
#define CC_LEGACY_{index:03d}_H

#include <stddef.h>

int mac_{index:03d}(const unsigned char* key, int key_len,
                    const unsigned char* data, size_t data_len,
                    unsigned char* output);

#endif
"""

PYTHON_TEMPLATE = """\
from __future__ import annotations

import hashlib
import hmac
import os
import ssl


def digest_{index:03d}(data: bytes, key: bytes) -> tuple[bytes, bytes, bytes, ssl.SSLContext]:
    context = ssl.create_default_context()
    digest = hashlib.sha256(data).digest()
    mac = hmac.new(key, data, digestmod="sha256")
    token = os.urandom(16)
    # Decoys are not calls: hashlib.md5(data); hash = "hashlib.sha1(data)"
    return digest, mac.digest(), token, context
"""

JAVA_TEMPLATE = """\
package cc.mod_{module:02d};

import java.security.MessageDigest;
import java.util.Base64;

public final class Hash_{index:03d} {{
    private Hash_{index:03d}() {{}}

    public static String digest(byte[] data) throws Exception {{
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        return Base64.getEncoder().encodeToString(md.digest(data));
    }}
}}
"""

GO_TEMPLATE = """\
package mod{module:02d}

import (
\t"crypto/sha256"
\t"encoding/hex"
)

func Digest{index:03d}(data []byte) string {{
\tsum := sha256.Sum256(data)
\treturn hex.EncodeToString(sum[:])
}}
"""

RUST_TEMPLATE = """\
use sha2::{{Digest, Sha256}};

pub fn digest_{index:03d}(data: &[u8]) -> Vec<u8> {{
    let mut hasher = Sha256::new();
    hasher.update(data);
    hasher.finalize().to_vec()
}}
"""

TS_TEMPLATE = """\
import {{ createHash }} from "node:crypto";

export function digest{index:03d}(data: Buffer): string {{
  return createHash("sha256").update(data).digest("hex");
}}
"""

JS_TEMPLATE = """\
const {{ createHash }} = require("node:crypto");

function digest{index:03d}(data) {{
  return createHash("sha256").update(data).digest("hex");
}}

module.exports = {{ digest{index:03d} }};
"""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _cpp_path(root: Path, index: int) -> Path:
    module = index % 20
    if index % 4 == 0:
        return root / "generated" / "cpp" / f"service_{index:03d}.cpp"
    return root / "src" / "core" / f"mod_{module:02d}" / "cpp" / f"service_{index:03d}.cpp"


def _cpp_header_path(root: Path, index: int) -> Path:
    module = index % 20
    return root / "include" / "core" / f"mod_{module:02d}" / f"service_{index:03d}.hpp"


def _c_path(root: Path, index: int) -> Path:
    module = index % 20
    if index % 5 == 0:
        return root / "generated" / "c" / f"legacy_{index:03d}.c"
    return root / "src" / "legacy" / f"mod_{module:02d}" / f"legacy_{index:03d}.c"


def _c_header_path(root: Path, index: int) -> Path:
    module = index % 20
    return root / "include" / "legacy" / f"mod_{module:02d}" / f"legacy_{index:03d}.h"


def _python_path(root: Path, index: int) -> Path:
    module = index % 20
    return root / "src" / "python" / f"mod_{module:02d}" / f"digest_{index:03d}.py"


def _other_path(root: Path, language: str, index: int) -> Path:
    module = index % 10
    extension = "rs" if language == "rust" else language
    return root / "services" / language / f"mod_{module:02d}" / f"item_{index:03d}.{extension}"


def _write_manifests(root: Path, counts: dict[str, int]) -> None:
    _write(
        root / "CMakeLists.txt",
        """\
cmake_minimum_required(VERSION 3.20)
project(CryptaLoomComplex LANGUAGES C CXX)

find_package(OpenSSL REQUIRED)
find_package(GmSSL REQUIRED)

file(GLOB_RECURSE CC_SOURCES CONFIGURE_DEPENDS
     "src/*.c" "src/*.cpp" "generated/*.c" "generated/*.cpp")
add_library(cryptaloom_complex STATIC ${CC_SOURCES})
target_include_directories(cryptaloom_complex PUBLIC include)
target_link_libraries(cryptaloom_complex PUBLIC OpenSSL::SSL OpenSSL::Crypto GmSSL::GmSSL)
""",
    )
    _write(
        root / "vcpkg.json",
        """\
{
  "name": "cryptaloom-complex",
  "version": "0.1.0",
  "dependencies": ["openssl", "gmssl"]
}
""",
    )
    _write(
        root / "conanfile.txt",
        """\
[requires]
openssl/3.0.0
gmssl/3.1.1

[generators]
CMakeDeps
""",
    )
    _write(
        root / "go.mod",
        """\
module example.com/cryptaloom-complex

go 1.24

require golang.org/x/crypto v0.40.0
""",
    )
    _write(
        root / "Cargo.toml",
        """\
[package]
name = "cryptaloom-complex"
version = "0.1.0"
edition = "2024"

[dependencies]
sha2 = "0.10"
""",
    )
    _write(
        root / "pom.xml",
        """\
<project>
  <modelVersion>4.0.0</modelVersion>
  <groupId>io.cryptaloom</groupId>
  <artifactId>complex</artifactId>
  <version>0.1.0</version>
</project>
""",
    )
    _write(
        root / "web" / "package.json",
        """\
{
  "name": "cryptaloom-complex-web",
  "version": "0.1.0",
  "private": true,
  "dependencies": {"typescript": "^5.9.0"}
}
""",
    )
    _write(
        root / "README.md",
        f"""\
# CryptaLoom complex multi-language corpus

Deterministic synthetic corpus generated by
`scripts/generate_complex_multilang_project.py`.

Counts: {counts["cpp"]} C++ sources, {counts["cpp_headers"]} C++ headers,
{counts["c"]} C sources, {counts["c_headers"]} C headers,
{counts["python"]} Python modules, {counts["java"]} Java files,
{counts["go"]} Go files, {counts["rust"]} Rust files,
{counts["javascript"]} JavaScript files, {counts["typescript"]} TypeScript files.

The C/C++ files deliberately contain known OpenSSL/GmSSL calls, plus calls in
comments, string literals and `#if 0` branches that must not be reported. The
Python modules contain known stdlib/cryptography calls and decoys.

Java/Go/Rust/JavaScript/TypeScript files are discovery-only for the v1.0 engine:
they are recorded in scan scope but are not source-analysed by the detector.
""",
    )


def generate(root: Path) -> dict[str, int]:
    counts = {
        "cpp": CPP_COUNT,
        "cpp_headers": CPP_HEADER_COUNT,
        "c": C_COUNT,
        "c_headers": C_HEADER_COUNT,
        "python": PYTHON_COUNT,
        "java": OTHER_COUNT,
        "go": OTHER_COUNT,
        "rust": OTHER_COUNT,
        "javascript": FRONTEND_COUNT,
        "typescript": FRONTEND_COUNT,
    }
    _write_manifests(root, counts)

    for index in range(CPP_COUNT):
        _write(
            _cpp_path(root, index),
            CPP_TEMPLATE.format(index=index, module=index % 20, layer=index % 5),
        )
    for index in range(CPP_HEADER_COUNT):
        _write(_cpp_header_path(root, index), CPP_HEADER_TEMPLATE.format(index=index))
    for index in range(C_COUNT):
        _write(_c_path(root, index), C_TEMPLATE.format(index=index))
    for index in range(C_HEADER_COUNT):
        _write(_c_header_path(root, index), C_HEADER_TEMPLATE.format(index=index))
    for index in range(PYTHON_COUNT):
        _write(_python_path(root, index), PYTHON_TEMPLATE.format(index=index))
    for index in range(OTHER_COUNT):
        _write(
            _other_path(root, "java", index),
            JAVA_TEMPLATE.format(index=index, module=index % 10),
        )
        _write(
            _other_path(root, "go", index),
            GO_TEMPLATE.format(index=index, module=index % 10),
        )
        _write(_other_path(root, "rust", index), RUST_TEMPLATE.format(index=index))
    for index in range(FRONTEND_COUNT):
        _write(_other_path(root, "ts", index), TS_TEMPLATE.format(index=index))
        _write(_other_path(root, "js", index), JS_TEMPLATE.format(index=index))

    source_files = sum(counts.values())
    print(f"generated {source_files} source files under {root}")
    print("counts:", ", ".join(f"{name}={value}" for name, value in counts.items()))
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("release-test") / "complex-multilang",
        help="output directory (must be empty unless --force is given)",
    )
    parser.add_argument(
        "--force", action="store_true", help="replace an existing generated directory"
    )
    args = parser.parse_args()

    root = args.output.resolve()
    if root.exists():
        if not args.force:
            raise SystemExit(f"refusing to overwrite existing directory: {root}")
        shutil.rmtree(root)
    root.mkdir(parents=True)
    generate(root)


if __name__ == "__main__":
    main()
