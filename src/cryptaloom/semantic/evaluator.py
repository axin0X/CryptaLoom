"""v0.3 semantic evaluator.

The evaluator turns a precise API hit into a semantic verdict. It never
searches source text and never guesses from names: every refinement is keyed by
an exact rule id and reads only the parsed arguments attached to that call.

When an API cannot prove a field, the field is ``unknown``, the reason is
recorded and the finding is sent to ``needs_review``. In particular:

* PSS versus OAEP versus bare PKCS#1 v1.5 are distinct;
* ECDSA is a signature scheme and ECDH is key exchange, even when both appear
  in the same file;
* SM2 signing, encryption and key exchange are mutually exclusive verdicts;
* a generic EVP signature call keeps ``algorithm=unknown`` even when its digest
  argument is SHA-256.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial

from cryptaloom.core.enums import (
    NOT_APPLICABLE,
    ArgumentKind,
    ConfidenceLevel,
    EvidenceType,
    FindingStatus,
    OperationType,
    ReviewStatus,
    UsageType,
)
from cryptaloom.core.models import ExtractedParameter, RuleDefinition, SemanticEvidence
from cryptaloom.detection.models import CallArgument, Hit

STATIC_RUNTIME_LIMITATION = "静态分析无法证明代码在运行时实际执行"


@dataclass(slots=True)
class _Judgement:
    algorithm: str
    usage: UsageType
    operation: OperationType
    parameters: list[ExtractedParameter] = field(default_factory=list)
    basis: list[str] = field(default_factory=list)
    unknown_fields: set[str] = field(default_factory=set)

    def note(self, message: str) -> None:
        self.basis.append(message)

    def unknown(self, name: str, reason: str) -> None:
        self.unknown_fields.add(name)
        self.basis.append(f"{name}: {reason}")


def _last(value: object) -> str:
    text = str(value)
    return text.rsplit(".", 1)[-1].strip()


def _digest(value: object) -> str:
    raw = _last(value)
    for prefix in ("EVP_", "evp_", "OSSLCIPHER_", "ossl_"):
        if raw.startswith(prefix):
            raw = raw[len(prefix) :]
            break
    token = raw.replace("_", "").replace("-", "").lower()
    aliases = {
        "sha1": "sha1",
        "sha224": "sha224",
        "sha256": "sha256",
        "sha384": "sha384",
        "sha512": "sha512",
        "sha3224": "sha3-224",
        "sha3256": "sha3-256",
        "sha3384": "sha3-384",
        "sha3512": "sha3-512",
        "sm3": "sm3",
        "md5": "md5",
        "blake2b": "blake2b",
        "blake2s": "blake2s",
    }
    return aliases.get(token, token)


def _mode(value: object) -> str | None:
    text = _last(value).lower()
    for mode in ("gcm", "cbc", "ecb", "ctr", "cfb", "ofb", "ccm", "eax", "ocb"):
        if mode in text:
            return mode
    return None


def _padding(value: object) -> str | None:
    text = _last(value).upper()
    aliases = {
        "RSA_PKCS1_OAEP_PADDING": "oaep",
        "RSA_PKCS1_PADDING": "pkcs1v15",
        "RSA_NO_PADDING": "none",
        "RSA_PKCS1_PSS_PADDING": "pss",
        "OAEP": "oaep",
        "PSS": "pss",
        "PKCS1V15": "pkcs1v15",
    }
    return aliases.get(text)


def _curve(value: object) -> str:
    return _last(value).lower().rstrip("()")


def _argument(hit: Hit, position: int, *, keyword: str | None = None) -> CallArgument | None:
    for arg in hit.arguments:
        if keyword is not None and arg.keyword == keyword:
            return arg
        if keyword is None and arg.keyword is None and arg.position == position:
            return arg
    return None


def _context(hit: Hit, position: int, *, keyword: str | None = None) -> CallArgument | None:
    for arg in hit.context:
        if keyword is not None and arg.keyword == keyword:
            return arg
        if keyword is None and arg.keyword is None and arg.position == position:
            return arg
    return None


def _named(hit: Hit, keyword: str, position: int) -> CallArgument | None:
    """Python APIs may provide the same parameter as keyword or positional."""
    return _argument(hit, position, keyword=keyword) or _argument(hit, position)


def _raw(arg: CallArgument | None) -> object | None:
    if arg is None:
        return None
    if arg.value is not None:
        return arg.value
    if arg.kind is ArgumentKind.NESTED_CALL:
        return arg.qualified or arg.text
    if arg.kind is ArgumentKind.CONSTANT:
        return arg.text
    return None


def _unknown_reason(arg: CallArgument | None) -> str:
    if arg is None:
        return "调用中未提供该参数"
    if arg.unknown_reason:
        return arg.unknown_reason
    if arg.kind is ArgumentKind.NAME:
        return f"参数 {arg.text} 来自变量，静态分析不能确定值"
    if arg.kind is ArgumentKind.NESTED_CALL:
        return f"嵌套调用 {arg.text} 的返回值无法静态确定"
    if arg.kind is ArgumentKind.EXPRESSION:
        return f"表达式 {arg.text} 未求值"
    return "参数值无法静态确定"


def _parameter(
    name: str,
    arg: CallArgument | None,
    *,
    normalise: Callable[[object], object] | None = None,
    sensitive: bool = False,
) -> ExtractedParameter | None:
    raw = None if sensitive else _raw(arg)
    if arg is None:
        return ExtractedParameter(
            name=name,
            kind=ArgumentKind.OMITTED,
            unknown_reason="调用中未提供该参数",
        )
    if raw is None:
        return ExtractedParameter(
            name=name,
            kind=arg.kind,
            unknown_reason=_unknown_reason(arg),
        )
    value = normalise(raw) if normalise is not None else raw
    if isinstance(value, (str, int, float, bool)):
        return ExtractedParameter(
            name=name,
            value=value,
            kind=arg.kind,
            expression=None if sensitive else arg.text[:80],
        )
    return ExtractedParameter(
        name=name,
        kind=arg.kind,
        unknown_reason=f"参数 {name} 规范化后仍无法表示",
    )


def _add(
    judgement: _Judgement,
    name: str,
    arg: CallArgument | None,
    *,
    normalise: Callable[[object], object] | None = None,
    sensitive: bool = False,
) -> None:
    parameter = _parameter(name, arg, normalise=normalise, sensitive=sensitive)
    if parameter is not None:
        judgement.parameters.append(parameter)


def _add_flag(judgement: _Judgement, name: str, arg: CallArgument | None) -> None:
    judgement.parameters.append(
        ExtractedParameter(
            name=name,
            value=arg is not None,
            kind=ArgumentKind.LITERAL,
        )
    )


def _first_nested(hit: Hit) -> CallArgument | None:
    for arg in hit.arguments:
        if arg.kind is ArgumentKind.NESTED_CALL and arg.qualified:
            return arg
    return None


def _nested_digest(arg: CallArgument | None, position: int = 0) -> CallArgument | None:
    if arg is None:
        return None
    for nested in arg.nested:
        if nested.position == position:
            return nested
    return arg.nested[0] if arg.nested else None


def _cipher(arg: CallArgument | None) -> dict[str, str | int]:
    text = str(_raw(arg) or "").lower()
    result: dict[str, str | int] = {}
    # ARIA is a distinct block cipher, never AES; check it before the AES
    # substring test. 3DES variants are checked before single DES.
    if "aria" in text:
        result["algorithm"] = "aria"
        for size in (128, 192, 256):
            if str(size) in text:
                result["key_size"] = size
                break
    elif "aes" in text:
        result["algorithm"] = "aes"
        for size in (128, 192, 256):
            if str(size) in text:
                result["key_size"] = size
                break
    elif "3des" in text or "des_ede3" in text or "des3" in text:
        result["algorithm"] = "3des"
    elif "camellia" in text:
        result["algorithm"] = "camellia"
    elif "sm4" in text:
        result["algorithm"] = "sm4"
    elif "rsa" in text:
        result["algorithm"] = "rsa"
    elif "chacha" in text:
        result["algorithm"] = "chacha20"
    elif "des" in text:
        result["algorithm"] = "des"
    mode = _mode(text)
    if mode:
        result["mode"] = mode
    if "oaep" in text:
        result["padding"] = "oaep"
    elif "pss" in text:
        result["padding"] = "pss"
    elif "pkcs1padding" in text or "pkcs1" in text:
        result["padding"] = "pkcs1v15"
    elif "pkcs5padding" in text or "pkcs5" in text:
        result["padding"] = "pkcs5"
    elif "pkcs7padding" in text or "pkcs7" in text:
        result["padding"] = "pkcs7"
    return result


def _base(rule: RuleDefinition, hit: Hit) -> _Judgement:
    judgement = _Judgement(
        algorithm=rule.semantic.algorithm,
        usage=rule.semantic.usage,
        operation=rule.semantic.operation_type,
    )
    if judgement.algorithm == NOT_APPLICABLE:
        judgement.note(
            "algorithm: not_applicable（该 API 不选择具体算法，这是已判定的结论而非缺失）"
        )
    judgement.note(
        f"规则 {rule.rule_id} 将精确符号 {hit.symbol} 定义为 "
        f"{judgement.algorithm}/{judgement.usage.value}/{judgement.operation.value}"
    )
    if hit.reference:
        judgement.operation = OperationType.CONFIGURATION
        judgement.note(
            "该命中是构造器作为参数传递的描述符引用（如 HMAC digestmod），不是直接调用；"
            "操作记为 configuration，算法身份由引用本身证明"
        )
    return judgement


_JWT_ALGORITHMS = {
    "hs256": "hmac-sha256",
    "hs384": "hmac-sha384",
    "hs512": "hmac-sha512",
    "rs256": "rsa",
    "rs384": "rsa",
    "rs512": "rsa",
    "ps256": "rsa",
    "ps384": "rsa",
    "ps512": "rsa",
    "es256": "ec",
    "es384": "ec",
    "es512": "ec",
    "eddsa": "ed25519",
}

_JWT_RULES = frozenset(
    {
        "crypto.api.python.pyjwt.encode",
        "crypto.api.python.python_jose.jwt_encode",
        "crypto.api.python.python_jose.jws_sign",
        "crypto.api.python.python_jose.jws_verify",
    }
)


def _judge_python(rule: RuleDefinition, hit: Hit, judgement: _Judgement) -> None:
    rule_id = rule.rule_id
    if rule_id in _JWT_RULES:
        arg = _named(hit, "algorithm", 2)
        raw = _raw(arg)
        if raw is None:
            judgement.unknown(
                "algorithm",
                "JWT/JWS 的 algorithm 参数不是字符串字面量，静态无法确定签名算法",
            )
        elif str(raw).lower() == "none":
            judgement.unknown("algorithm", "JWT alg=none 表示无签名，不属于密码算法")
        else:
            mapped = _JWT_ALGORITHMS.get(str(raw).lower())
            if mapped is None:
                judgement.unknown("algorithm", f"JWT/JWS 算法 {raw!r} 未登记映射")
            else:
                judgement.algorithm = mapped
                judgement.note(f"JWT/JWS 的 algorithm 参数为 {raw!r}，映射到 {mapped}")
    elif rule_id == "crypto.api.python.hashlib.new":
        arg = _named(hit, "name", 0)
        raw = _raw(arg)
        if raw is None:
            judgement.unknown("algorithm", _unknown_reason(arg))
        else:
            judgement.algorithm = _digest(raw)
            judgement.note(f"hashlib.new 的第一个参数为 {raw!r}，据此确定摘要算法")
    elif rule_id == "crypto.api.python.hashlib.kdf":
        if hit.symbol.endswith("pbkdf2_hmac"):
            judgement.algorithm = "pbkdf2"
            judgement.note("符号 hashlib.pbkdf2_hmac 确定 KDF 为 PBKDF2")
            _add(judgement, "digest", _named(hit, "hash_name", 0), normalise=_digest)
            _add(judgement, "iterations", _named(hit, "iterations", 3))
        else:
            judgement.algorithm = "scrypt"
            judgement.note("符号 hashlib.scrypt 确定 KDF 为 scrypt")
            for index, name in ((1, "n"), (2, "r"), (3, "p")):
                _add(judgement, name, _named(hit, name, index))
    elif rule_id == "crypto.api.python.hashlib.blake2":
        judgement.algorithm = "blake2b" if hit.symbol.endswith("blake2b") else "blake2s"
        judgement.note(f"符号 {hit.symbol} 明确确定 BLAKE2 变体，无需从参数推断")
        key_arg = _named(hit, "key", 2)
        if key_arg is not None:
            # A keyed BLAKE2 construction is a MAC, not a plain digest. The
            # presence of the key= argument proves keyed mode even when the key
            # value itself is dynamic; the value is never inspected.
            judgement.usage = UsageType.MAC
            judgement.operation = OperationType.MAC
            judgement.note("检测到 key= 参数：带密钥的 BLAKE2 属于 MAC，而非普通消息摘要")
            _add_flag(judgement, "key_present", key_arg)
    elif rule_id == "crypto.api.python.hmac.digest":
        arg = _named(hit, "digestmod", 2) or _named(hit, "digest", 2)
        digest = _raw(arg)
        if digest is None:
            judgement.unknown("algorithm", _unknown_reason(arg))
        else:
            resolved = f"hmac-{_digest(digest)}"
            # The registry spells HMAC-SM3 as sm3-hmac; keep one identity.
            judgement.algorithm = "sm3-hmac" if resolved == "hmac-sm3" else resolved
            judgement.note(f"第三个参数（digestmod/digest）为 {digest!r}，据此确定 HMAC 底层摘要")
        _add(judgement, "digest", arg, normalise=_digest)
    elif rule_id in {"crypto.api.python.random.source", "crypto.api.python.random.secrets"}:
        arg = _named(hit, "nbytes", 0) or _named(hit, "size", 0)
        if arg is None and any(
            hit.symbol.endswith(name) for name in ("token_bytes", "token_hex", "token_urlsafe")
        ):
            # CPython's secrets helpers default nbytes to 32.
            arg = CallArgument(
                position=0,
                kind=ArgumentKind.CONSTANT,
                text="32",
                value=32,
            )
        _add(judgement, "bytes_requested", arg)
    elif rule_id == "crypto.api.python.ssl.context":
        if hit.symbol.endswith("SSLContext"):
            _add(judgement, "protocol", _named(hit, "protocol", 0))
        else:
            # ``create_default_context`` has no protocol parameter; CPython
            # hard-codes a client context. Record that instead of treating the
            # first argument (``purpose=``) as a protocol.
            _add(
                judgement,
                "protocol",
                CallArgument(
                    position=-1,
                    kind=ArgumentKind.CONSTANT,
                    text="PROTOCOL_TLS_CLIENT",
                    value="PROTOCOL_TLS_CLIENT",
                ),
            )
            judgement.note(
                "create_default_context 不接受 protocol 参数，固定使用 "
                "PROTOCOL_TLS_CLIENT 的安全默认值"
            )
    elif rule_id == "crypto.api.python.cryptography.padding_pss":
        mgf = _named(hit, "mgf", 0)
        _add(judgement, "mgf_digest", _nested_digest(mgf), normalise=_digest)
        _add(judgement, "salt_length", _named(hit, "salt_length", 1))
        judgement.note("PSS 对象只证明签名方案配置，不证明签名已执行")
    elif rule_id == "crypto.api.python.cryptography.padding_oaep":
        _add(judgement, "digest", _named(hit, "algorithm", 1), normalise=_digest)
        _add(
            judgement,
            "mgf_digest",
            _nested_digest(_named(hit, "mgf", 0)),
            normalise=_digest,
        )
        _add_flag(judgement, "label_present", _named(hit, "label", 2))
        judgement.note("OAEP 对象属于公钥加密方案配置；构造它不等于执行了加密或解密")
    elif rule_id == "crypto.api.python.cryptography.padding_pkcs1v15":
        judgement.note("PKCS#1 v1.5 是填充配置对象，构造它不区分签名与加密")
        judgement.unknown("usage", "PKCS#1 v1.5 同时用于签名和加密，单独构造无法区分")
    elif rule_id == "crypto.api.python.cryptography.rsa_keygen":
        _add(judgement, "public_exponent", _named(hit, "public_exponent", 0))
        _add(judgement, "key_size", _named(hit, "key_size", 1))
    elif rule_id == "crypto.api.python.cryptography.ec_keygen":
        _add(judgement, "curve", _named(hit, "curve", 0), normalise=_curve)
        judgement.note("曲线来自 generate_private_key 的第一个参数；密钥用途仍不由生成调用固定")
    elif rule_id == "crypto.api.python.cryptography.ecdh":
        judgement.note("符号 ec.ECDH 明确属于密钥交换，不得与 ECDSA 混用")
    elif rule_id == "crypto.api.python.cryptography.ecdsa":
        judgement.note("ECDSA 对象只配置签名方案；方向由后续 sign/verify 调用决定")
        _add(judgement, "digest", _argument(hit, 0), normalise=_digest)
    elif rule_id == "crypto.api.python.cryptography.kdf_hkdf":
        _add(judgement, "digest", _named(hit, "algorithm", 0), normalise=_digest)
        _add(judgement, "length", _named(hit, "length", 1))
        _add_flag(judgement, "salt_present", _named(hit, "salt", 2))
        _add_flag(judgement, "info_present", _named(hit, "info", 3))
    elif rule_id == "crypto.api.python.cryptography.cipher":
        algorithm_arg = _named(hit, "algorithm", 0)
        mode_arg = _named(hit, "mode", 1)
        details = _cipher(algorithm_arg)
        if details:
            judgement.note(f"从 Cipher 参数解析出 {details}")
            for name, value in details.items():
                judgement.parameters.append(
                    ExtractedParameter(name=name, value=value, kind=ArgumentKind.NESTED_CALL)
                )
        else:
            judgement.unknown("algorithm", _unknown_reason(algorithm_arg))
        mode = _mode(_raw(mode_arg)) if mode_arg else None
        if mode:
            judgement.parameters.append(
                ExtractedParameter(name="mode", value=mode, kind=ArgumentKind.NESTED_CALL)
            )
        else:
            judgement.unknown("mode", _unknown_reason(mode_arg))
        judgement.unknown("usage", "单独的 Cipher 构造不区分 encryptor 与 decryptor")
        judgement.note("Cipher 构造是密码参数配置；encryptor()/decryptor() 才决定方向")
    elif rule_id == "crypto.api.python.pycryptodome.aes":
        mode_arg = _named(hit, "mode", 1)
        mode = _mode(_raw(mode_arg)) if mode_arg else None
        if mode:
            judgement.parameters.append(
                ExtractedParameter(name="mode", value=mode, kind=ArgumentKind.CONSTANT)
            )
        else:
            judgement.unknown("mode", _unknown_reason(mode_arg))
        judgement.unknown("usage", "AES.new 同时服务于加密与解密，第二个参数是工作模式而非方向")
        judgement.note("AES.new 构造是密码参数配置；encrypt/decrypt 才决定方向")
    elif rule_id == "crypto.api.python.pycryptodome.rsa_keygen":
        _add(judgement, "key_size", _named(hit, "bits", 0))
        _add(judgement, "public_exponent", _named(hit, "e", 2))
    elif rule_id == "crypto.api.python.pycryptodome.pbkdf2":
        _add(judgement, "iterations", _argument(hit, 1))
        _add(judgement, "dklen", _argument(hit, 2))
        _add(judgement, "prf", _argument(hit, 3), normalise=_digest)
    elif rule_id.startswith("crypto.api.python.cryptography.rsa_"):
        _add(judgement, "key_size", _context(hit, 0, keyword="key_size"))
        _add(judgement, "public_exponent", _context(hit, 0, keyword="public_exponent"))
        padding_arg = _named(hit, "padding", 1)
        padding = _padding(_raw(padding_arg))
        if padding:
            judgement.parameters.append(
                ExtractedParameter(name="padding", value=padding, kind=ArgumentKind.NESTED_CALL)
            )
            judgement.note(f"接收者由已知 RSA 工厂绑定，方法参数确定 padding={padding}")
        else:
            unresolved = _parameter("padding", padding_arg)
            if unresolved is not None:
                judgement.parameters.append(unresolved)
            judgement.unknown("padding", _unknown_reason(padding_arg))
    elif rule_id in {
        "crypto.api.python.cryptography.ecdsa_sign",
        "crypto.api.python.cryptography.ecdsa_verify",
    }:
        if rule_id.endswith("sign"):
            digest_arg = _named(hit, "signature_algorithm", 1)
        else:
            digest_arg = _named(hit, "signature_algorithm", 2)
        _add(judgement, "digest", digest_arg, normalise=_digest)
        _add(
            judgement,
            "curve",
            _context(hit, 0, keyword="curve") or _context(hit, 0),
            normalise=_curve,
        )
    elif rule_id == "crypto.api.python.cryptography.ecdh_exchange":
        _add(
            judgement,
            "curve",
            _context(hit, 0, keyword="curve") or _context(hit, 0),
            normalise=_curve,
        )
        judgement.note("接收者由已知 EC 私钥工厂绑定，方法 exchange 属于密钥交换")
    # -- v1.2 quality hardening ------------------------------------------------
    elif rule_id == "crypto.api.python.hashlib.dynamic_dispatch":
        judgement.unknown("algorithm", "getattr(hashlib, name) 的构造器在运行时选择，静态无法确定")
        judgement.note(
            "仅证明通过 hashlib 模块动态取得构造器并调用；hashlib 构造器均为摘要族，"
            "usage 记 message_digest，具体算法保持 unknown"
        )
    elif rule_id in {
        "crypto.api.python.cryptography.ed25519_key",
        "crypto.api.python.cryptography.x25519_key",
        "crypto.api.python.cryptography.ed448_key",
        "crypto.api.python.cryptography.x448_key",
    }:
        curve = rule.semantic.algorithm
        judgement.parameters.append(
            ExtractedParameter(name="curve", value=curve, kind=ArgumentKind.CONSTANT)
        )
        judgement.note(f"曲线由 API 身份固定为 {curve}，无需参数证明")
    elif rule_id in {
        "crypto.api.python.cryptography.ed25519_sign",
        "crypto.api.python.cryptography.ed25519_verify",
        "crypto.api.python.cryptography.ed448_sign",
        "crypto.api.python.cryptography.ed448_verify",
    }:
        curve = rule.semantic.algorithm
        judgement.parameters.append(
            ExtractedParameter(name="curve", value=curve, kind=ArgumentKind.CONSTANT)
        )
        judgement.note("接收者由已知 EdDSA 密钥工厂绑定；EdDSA 签名不接受外部摘要参数")
    elif rule_id in {
        "crypto.api.python.cryptography.x25519_exchange",
        "crypto.api.python.cryptography.x448_exchange",
    }:
        curve = rule.semantic.algorithm
        judgement.parameters.append(
            ExtractedParameter(name="curve", value=curve, kind=ArgumentKind.CONSTANT)
        )
        judgement.note("接收者由已知 X25519/X448 私钥工厂绑定，方法 exchange 属于密钥交换")
    elif rule_id == "crypto.api.python.cryptography.algorithm_descriptor":
        tail = hit.symbol.rsplit(".", 1)[-1].lower()
        families = {
            "aes": "aes",
            "camellia": "camellia",
            "aria": "aria",
            "chacha20": "chacha20",
            "tripledes": "3des",
            "sm4": "sm4",
        }
        judgement.algorithm = families.get(tail, "unknown")
        judgement.note(f"算法描述符 {hit.symbol} 只选择算法，不决定加解密方向；usage 保持 unknown")
    elif rule_id == "crypto.api.python.cryptography.mode_descriptor":
        mode = hit.symbol.rsplit(".", 1)[-1].lower()
        judgement.parameters.append(
            ExtractedParameter(name="mode", value=mode, kind=ArgumentKind.CONSTANT)
        )
        judgement.note("模式描述符只选择工作模式，不选择算法；algorithm 记 not_applicable")
    elif rule_id in {
        "crypto.api.python.cryptography.kdf_pbkdf2hmac",
        "crypto.api.python.cryptography.pbkdf2hmac_derive",
    }:
        source = hit.arguments if rule_id.endswith("pbkdf2hmac") else hit.context
        pseudo = Hit(
            rule_id=rule.rule_id,
            symbol=hit.symbol,
            line_start=hit.line_start,
            line_end=hit.line_end,
            excerpt=hit.excerpt,
            arguments=source,
        )
        _add(judgement, "digest", _named(pseudo, "algorithm", 0), normalise=_digest)
        _add(judgement, "length", _named(pseudo, "length", 1))
        _add_flag(judgement, "salt_present", _named(pseudo, "salt", 2))
        _add(judgement, "iterations", _named(pseudo, "iterations", 3))
    elif rule_id in {
        "crypto.api.python.cryptography.kdf_hkdfexpand",
        "crypto.api.python.cryptography.hkdfexpand_derive",
    }:
        source = hit.arguments if rule_id.endswith("hkdfexpand") else hit.context
        pseudo = Hit(
            rule_id=rule.rule_id,
            symbol=hit.symbol,
            line_start=hit.line_start,
            line_end=hit.line_end,
            excerpt=hit.excerpt,
            arguments=source,
        )
        _add(judgement, "digest", _named(pseudo, "algorithm", 0), normalise=_digest)
        _add(judgement, "length", _named(pseudo, "length", 1))
        _add_flag(judgement, "info_present", _named(pseudo, "info", 2))
    elif rule_id == "crypto.api.python.cryptography.hkdf_derive":
        _add(judgement, "digest", _context(hit, 0, keyword="algorithm"), normalise=_digest)
        _add(judgement, "length", _context(hit, 1, keyword="length"))
        _add_flag(judgement, "salt_present", _context(hit, 2, keyword="salt"))
        _add_flag(judgement, "info_present", _context(hit, 3, keyword="info"))
        judgement.note("接收者由已知 HKDF 构造绑定（含内联构造），方法 derive 执行密钥派生")
    elif rule_id in {
        "crypto.api.python.cryptography.kdf_concatkdf",
        "crypto.api.python.cryptography.concatkdf_derive",
    }:
        source = hit.arguments if rule_id.endswith("concatkdf") else hit.context
        pseudo = Hit(
            rule_id=rule.rule_id,
            symbol=hit.symbol,
            line_start=hit.line_start,
            line_end=hit.line_end,
            excerpt=hit.excerpt,
            arguments=source,
        )
        _add(judgement, "digest", _named(pseudo, "algorithm", 0), normalise=_digest)
        _add(judgement, "length", _named(pseudo, "length", 1))
    elif rule_id in {
        "crypto.api.python.cryptography.kdf_kbkdf",
        "crypto.api.python.cryptography.kbkdf_derive",
    }:
        source = hit.arguments if rule_id.endswith("kbkdf") else hit.context
        pseudo = Hit(
            rule_id=rule.rule_id,
            symbol=hit.symbol,
            line_start=hit.line_start,
            line_end=hit.line_end,
            excerpt=hit.excerpt,
            arguments=source,
        )
        _add(judgement, "digest", _named(pseudo, "algorithm", 0), normalise=_digest)
        _add(judgement, "length", _named(pseudo, "length", 1))
    elif rule_id in {
        "crypto.api.python.cryptography.cipher_encryptor",
        "crypto.api.python.cryptography.cipher_decryptor",
        "crypto.api.python.cryptography.cipher_enc_update",
        "crypto.api.python.cryptography.cipher_enc_finalize",
        "crypto.api.python.cryptography.cipher_dec_update",
        "crypto.api.python.cryptography.cipher_dec_finalize",
    }:
        details = _cipher(_context(hit, 0, keyword="algorithm") or _context(hit, 0))
        if details:
            for name, value in details.items():
                judgement.parameters.append(
                    ExtractedParameter(name=name, value=value, kind=ArgumentKind.NESTED_CALL)
                )
            if "algorithm" in details:
                judgement.algorithm = str(details["algorithm"])
        else:
            judgement.unknown("algorithm", "Cipher 构造参数不可证明（接收者绑定缺失或算法为变量）")
        mode_arg = _context(hit, 1, keyword="mode")
        mode = _mode(_raw(mode_arg)) if mode_arg else None
        if mode:
            judgement.parameters.append(
                ExtractedParameter(name="mode", value=mode, kind=ArgumentKind.NESTED_CALL)
            )
        judgement.note("方向与算法来自同一函数内可证明的 Cipher 工厂绑定（encryptor/decryptor）")
    elif rule_id in {
        "crypto.api.python.cryptography.aesgcm_encrypt",
        "crypto.api.python.cryptography.aesgcm_decrypt",
        "crypto.api.python.cryptography.chacha20poly1305_encrypt",
        "crypto.api.python.cryptography.chacha20poly1305_decrypt",
        "crypto.api.python.cryptography.aessiv_encrypt",
        "crypto.api.python.cryptography.aessiv_decrypt",
        "crypto.api.python.cryptography.aesccm_encrypt",
        "crypto.api.python.cryptography.aesccm_decrypt",
        "crypto.api.python.cryptography.aesocb3_encrypt",
        "crypto.api.python.cryptography.aesocb3_decrypt",
        "crypto.api.python.cryptography.aesgcmsiv_encrypt",
        "crypto.api.python.cryptography.aesgcmsiv_decrypt",
    }:
        judgement.note(
            "接收者由已知 AEAD 构造绑定（含内联构造）；方向由方法名证明，nonce/AAD 不提取"
        )
    elif rule_id in {
        "crypto.api.python.cryptography.fernet_encrypt",
        "crypto.api.python.cryptography.fernet_decrypt",
    }:
        judgement.note(
            "接收者由已知 Fernet 构造绑定；Fernet 是 AES-128-CBC + HMAC-SHA256 复合构造，"
            "不是标准单一 AEAD 算法族"
        )
    elif rule_id == "crypto.api.python.cryptography.fernet":
        judgement.note("Fernet 密钥为 32 字节 url-safe base64（16 字节签名密钥 + 16 字节加密密钥）")
    elif rule_id == "crypto.api.python.cryptography.fernet_keygen":
        judgement.parameters.append(
            ExtractedParameter(name="bytes_requested", value=32, kind=ArgumentKind.CONSTANT)
        )
        judgement.note("Fernet.generate_key 固定返回 32 字节新密钥（内部 os.urandom）")
    elif rule_id == "crypto.api.python.cryptography.hmac_hmac":
        _add(judgement, "digest", _argument(hit, 1), normalise=_digest)
        judgement.note("HMAC 构造只配置密钥与摘要；密钥值不检查，finalize/verify 才执行操作")
    elif rule_id == "crypto.api.python.cryptography.cmac":
        details = _cipher(_argument(hit, 1))
        if "algorithm" in details:
            judgement.algorithm = str(details["algorithm"])
            judgement.note(f"CMAC 底层分组密码由嵌套参数证明：{details['algorithm']}")
        else:
            judgement.unknown("algorithm", "CMAC 的算法参数不可证明")
    elif rule_id == "crypto.api.python.cryptography.poly1305":
        judgement.note("Poly1305 是一次性密钥 MAC；密钥值不检查，也不证明密钥未重用")
    elif rule_id in {
        "crypto.api.python.cryptography.aessiv",
        "crypto.api.python.cryptography.aesccm",
        "crypto.api.python.cryptography.aesocb3",
        "crypto.api.python.cryptography.aesgcmsiv",
    }:
        if rule_id.endswith("aesccm"):
            _add(judgement, "tag_length", _named(hit, "tag_length", 1))
        judgement.note("构造 AEAD 参数对象只证明算法选择，不证明执行了 encrypt/decrypt")
    elif rule_id == "crypto.api.python.cryptography.dsa_keygen":
        _add(judgement, "key_size", _named(hit, "key_size", 0))
    elif rule_id == "crypto.api.python.cryptography.dh_params":
        _add(judgement, "generator", _named(hit, "generator", 0))
        _add(judgement, "key_size", _named(hit, "key_size", 1))
    elif rule_id == "crypto.api.python.cryptography.x509_load":
        judgement.parameters.append(
            ExtractedParameter(
                name="certificate_evidence",
                value="cryptography_x509_api",
                kind=ArgumentKind.CONSTANT,
            )
        )
        judgement.note("证书加载只证明代码处理 X.509 证书，不证明证书链校验通过或证书可信")
    elif rule_id == "crypto.api.python.cryptography.serialization_load":
        judgement.unknown("algorithm", "加载的密钥类型由序列化内容决定，调用本身不能证明")
        judgement.note("仅证明加载了 PEM/DER 私钥材料；不检查口令保护，也不推断密钥算法")
    elif rule_id in {
        "crypto.api.python.cryptography.hash_shake128",
        "crypto.api.python.cryptography.hash_shake256",
    }:
        judgement.unknown("usage", "SHAKE 是 XOF，可用于摘要或 KDF，构造本身不区分用途")
    elif rule_id in {
        "crypto.api.python.pycryptodome.aes_encrypt",
        "crypto.api.python.pycryptodome.aes_decrypt",
        "crypto.api.python.pycryptodome.aes_update",
        "crypto.api.python.pycryptodome.aes_finalize",
    }:
        mode_arg = _context(hit, 1, keyword="mode")
        mode = _mode(_raw(mode_arg)) if mode_arg else None
        if mode:
            judgement.parameters.append(
                ExtractedParameter(name="mode", value=mode, kind=ArgumentKind.CONSTANT)
            )
        judgement.note("接收者由已知 AES.new 工厂绑定；工作模式来自构造参数")
    elif rule_id in {
        "crypto.api.python.pycryptodome.chacha20poly1305_encrypt",
        "crypto.api.python.pycryptodome.chacha20poly1305_decrypt",
        "crypto.api.python.pycryptodome.chacha20poly1305_update",
        "crypto.api.python.pycryptodome.chacha20poly1305_finalize",
    }:
        judgement.note("接收者由已知 ChaCha20_Poly1305.new 工厂绑定；方向由方法名证明")
    elif rule_id == "crypto.api.python.pycryptodome.des3":
        mode_arg = _named(hit, "mode", 1)
        mode = _mode(_raw(mode_arg)) if mode_arg else None
        if mode:
            judgement.parameters.append(
                ExtractedParameter(name="mode", value=mode, kind=ArgumentKind.CONSTANT)
            )
        else:
            judgement.unknown("mode", _unknown_reason(mode_arg))
        judgement.unknown("usage", "DES3.new 同时服务于加密与解密，构造不区分方向")


def _gmssl_sm4_context(hit: Hit, judgement: _Judgement) -> None:
    """Record only context proven by the exact GmSSL SM4 symbol or argument."""
    symbol = hit.symbol.lower()
    mode: str | None = None
    padding: str | None = None
    authentication: str | None = None
    iv_required: bool | None = None

    if "_gcm_" in symbol:
        mode, padding, authentication, iv_required = "gcm", "none", "aead_tag", True
    elif "_ccm_" in symbol:
        mode, padding, authentication, iv_required = "ccm", "none", "aead_tag", True
    elif "_xts_" in symbol:
        mode, padding, authentication, iv_required = "xts", "none", "none", True
    elif "_cbc_padding_" in symbol:
        mode, padding, authentication, iv_required = "cbc", "pkcs7", "unknown", True
    elif "_cbc_" in symbol:
        mode, padding, authentication, iv_required = "cbc", "none", "unknown", True
    elif "_ctr" in symbol:
        mode, padding, authentication, iv_required = "ctr", "none", "unknown", True
    elif "_cfb_" in symbol:
        mode, padding, authentication, iv_required = "cfb", "none", "unknown", True
    elif "_ofb_" in symbol:
        mode, padding, authentication, iv_required = "ofb", "none", "unknown", True
    elif symbol == "sm4_encrypt" or symbol == "sm4_encrypt_blocks":
        mode, padding, authentication, iv_required = "ecb", "none", "unknown", False
    elif symbol.startswith("sm4_set_"):
        mode, padding, authentication, iv_required = None, None, None, None

    for name, value in (
        ("mode", mode),
        ("padding", padding),
        ("authentication", authentication),
        ("block_size", 128),
        ("key_size", 128),
    ):
        if value is None:
            judgement.unknown(name, f"符号 {hit.symbol} 不能确定该 SM4 上下文")
        else:
            judgement.parameters.append(
                ExtractedParameter(name=name, value=value, kind=ArgumentKind.CONSTANT)
            )
    if iv_required is None:
        judgement.unknown("iv_required", f"符号 {hit.symbol} 不能证明是否需要 IV/CTR")
    else:
        judgement.parameters.append(
            ExtractedParameter(name="iv_required", value=iv_required, kind=ArgumentKind.CONSTANT)
        )
    if mode in {"gcm", "ccm"}:
        for name, position in (("iv_length", 2), ("tag_size_bytes", 8)):
            arg = _argument(hit, position)
            parameter = _parameter(name, arg)
            if parameter is not None:
                judgement.parameters.append(parameter)
                if parameter.unknown_reason:
                    judgement.unknown(name, parameter.unknown_reason)
        judgement.note("GCM/CCM 的 IV 长度与 tag 长度来自精确参数的实参；变量值保持 unknown")


def _gmssl_sm9_context(hit: Hit, judgement: _Judgement, rule_id: str) -> None:
    symbol = hit.symbol
    judgement.parameters.append(
        ExtractedParameter(name="scheme", value="sm9", kind=ArgumentKind.CONSTANT)
    )
    if "key_exchange" in rule_id:
        _add(judgement, "user_id", _argument(hit, 3))
        _add(judgement, "peer_id", _argument(hit, 5))
    elif symbol == "sm9_verify_finish":
        _add(judgement, "user_id", _argument(hit, 4))
    elif symbol in {
        "sm9_do_verify",
        "sm9_encrypt",
        "sm9_do_encrypt",
        "sm9_decrypt",
        "sm9_do_decrypt",
        "sm9_kem_encrypt",
        "sm9_kem_decrypt",
    }:
        _add(judgement, "user_id", _argument(hit, 1))


def _gmssl_zuc_context(hit: Hit, judgement: _Judgement) -> None:
    symbol = hit.symbol.lower()
    algorithm = "zuc256" if "zuc256" in symbol else "zuc"
    key_size = 256 if algorithm == "zuc256" else 128
    iv_size = 23 if algorithm == "zuc256" else 16
    if "_eia_" in symbol or "_mac_" in symbol:
        mode = "eia" if "_eia_" in symbol else "mac"
        authentication = "zuc-mac"
    else:
        mode = "eea" if "_eea_" in symbol else "stream"
        authentication = "unknown"
    judgement.algorithm = algorithm
    for name, value in (
        ("mode", mode),
        ("authentication", authentication),
        ("key_size", key_size),
        ("iv_size", iv_size),
    ):
        judgement.parameters.append(
            ExtractedParameter(name=name, value=value, kind=ArgumentKind.CONSTANT)
        )
    judgement.note(f"符号 {hit.symbol} 明确属于 {algorithm} 的 {mode} 用途")


def _judge_botan(rule_id: str, hit: Hit, judgement: _Judgement) -> None:
    """Botan factories name their algorithm in the first string argument."""
    if rule_id.endswith("hash_factory"):
        value = _raw(_argument(hit, 0))
        if value is not None:
            judgement.algorithm = _digest(value)
            judgement.note(f"Botan 哈希工厂第 1 个参数为 {value!r}，据此确定摘要算法")
        else:
            judgement.unknown("algorithm", "哈希工厂的算法名来自变量或表达式，静态无法确定")
    elif rule_id.endswith("cipher_factory"):
        arg = _argument(hit, 0)
        details = _cipher(arg)
        if details:
            for name, value in details.items():
                judgement.parameters.append(
                    ExtractedParameter(name=name, value=value, kind=ArgumentKind.LITERAL)
                )
            judgement.algorithm = str(details["algorithm"])
            judgement.note(f"Botan 分组密码工厂第 1 个参数解析出 {details}")
        else:
            judgement.unknown("algorithm", _unknown_reason(arg))
    elif rule_id.endswith("mac_factory"):
        value = _raw(_argument(hit, 0))
        text = str(value or "").strip()
        if text.upper().startswith("HMAC(") and text.endswith(")"):
            digest = _digest(text[5:-1])
            judgement.algorithm = f"hmac-{digest}"
            judgement.note(f"Botan MAC 工厂参数 {text!r} 是 HMAC，摘要为 {digest}")
        elif text.lower() in {"poly1305", "cmac"}:
            judgement.unknown(
                "algorithm",
                f"Botan MAC 工厂参数 {text!r} 不能唯一映射到已登记算法",
            )
        else:
            judgement.unknown("algorithm", "MAC 工厂的算法名来自变量或无法识别的字符串")


def _judge_c(rule: RuleDefinition, hit: Hit, judgement: _Judgement) -> None:
    rule_id = rule.rule_id
    if rule_id.startswith("crypto.api.cpp.botan."):
        _judge_botan(rule_id, hit, judgement)
    elif rule_id == "crypto.api.c.libsodium.pwhash_generic":
        if hit.symbol == "crypto_pwhash":
            alg = _argument(hit, 7)
            # The algorithm argument is either a preprocessor macro or one of
            # the crypto_pwhash_alg_*() accessor calls; both spell the variant.
            value = alg.text.strip().rstrip("()") if alg is not None and alg.text else None
            variants = {
                "crypto_pwhash_ALG_ARGON2ID13": "argon2id",
                "crypto_pwhash_ALG_ARGON2I13": "argon2i",
                "crypto_pwhash_alg_argon2id13": "argon2id",
                "crypto_pwhash_alg_argon2i13": "argon2i",
            }
            variant = variants.get(value) if isinstance(value, str) else None
            if variant is not None:
                judgement.algorithm = variant
                judgement.note(f"crypto_pwhash 第 8 个参数为 {value}，据此确定 Argon2 变体")
            else:
                judgement.unknown(
                    "algorithm",
                    "crypto_pwhash 的 alg 参数不是已知的 ARGON2ID13/ARGON2I13 常量；"
                    "ALG_DEFAULT 的默认变体随 libsodium 版本变化，静态不猜测",
                )
        else:
            judgement.unknown(
                "algorithm",
                "crypto_pwhash_str_verify 的算法编码在哈希字符串前缀中，静态不解析",
            )
    elif rule_id in {"crypto.api.c.openssl.digest_sign", "crypto.api.c.openssl.digest_verify"}:
        nested = _first_nested(hit)
        _add(judgement, "digest", nested, normalise=_digest)
        judgement.unknown("algorithm", "签名算法由 EVP_PKEY 决定，摘要参数不能证明 RSA/ECDSA/SM2")
    elif rule_id in {
        "crypto.api.c.openssl.symmetric_encrypt",
        "crypto.api.c.openssl.symmetric_decrypt",
    }:
        nested = _first_nested(hit)
        details = _cipher(nested)
        if details:
            for parameter_name, parameter_value in details.items():
                judgement.parameters.append(
                    ExtractedParameter(
                        name=parameter_name,
                        value=str(parameter_value),
                        kind=ArgumentKind.NESTED_CALL,
                    )
                )
            if "algorithm" in details:
                judgement.algorithm = str(details["algorithm"])
            judgement.note(f"从嵌套 EVP_CIPHER 调用解析出 {details}")
        else:
            judgement.unknown("algorithm", _unknown_reason(nested))
    elif rule_id == "crypto.api.c.openssl.key_exchange":
        judgement.unknown("algorithm", "通用 EVP_PKEY_derive 不能区分 DH/ECDH/X25519/KDF")
    elif rule_id in {
        "crypto.api.c.openssl.public_key_encrypt",
        "crypto.api.c.openssl.public_key_decrypt",
    }:
        if hit.symbol.startswith("RSA_"):
            judgement.algorithm = "rsa"
            judgement.note(f"符号 {hit.symbol} 明确属于 RSA 低层接口")
        else:
            judgement.unknown("algorithm", "通用 EVP_PKEY 接口不能证明具体公钥算法")
        padding_arg = _argument(hit, 4)
        padding = _padding(_raw(padding_arg))
        if padding:
            judgement.parameters.append(
                ExtractedParameter(name="padding", value=padding, kind=ArgumentKind.CONSTANT)
            )
        else:
            unresolved = _parameter("padding", padding_arg)
            if unresolved is not None:
                judgement.parameters.append(unresolved)
            judgement.unknown("padding", _unknown_reason(padding_arg))
    elif rule_id == "crypto.api.c.openssl.digest":
        nested = _first_nested(hit)
        _add(judgement, "algorithm", nested, normalise=_digest)
        if nested is not None and _raw(nested) is not None:
            judgement.algorithm = _digest(_raw(nested))
    elif rule_id == "crypto.api.c.openssl.mac":
        _add(judgement, "digest", _first_nested(hit), normalise=_digest)
    elif rule_id == "crypto.api.c.openssl.pbkdf2":
        _add(judgement, "iterations", _argument(hit, 4))
        _add(judgement, "key_length", _argument(hit, 6))
        if hit.symbol.endswith("_SHA1"):
            judgement.parameters.append(
                ExtractedParameter(name="prf", value="sha1", kind=ArgumentKind.CONSTANT)
            )
        else:
            _add(judgement, "prf", _argument(hit, 5), normalise=_digest)
    elif rule_id == "crypto.api.c.openssl.random":
        _add(judgement, "bytes_requested", _named(hit, "num", 1))
    elif rule_id == "crypto.api.c.openssl.rsa_keygen":
        position = 0 if hit.symbol == "RSA_generate_key" else 1
        _add(judgement, "key_size", _argument(hit, position))
    elif rule_id in {"crypto.api.c.gmssl.sm2_sign", "crypto.api.c.gmssl.sm2_verify"}:
        _add(judgement, "user_id", _argument(hit, 2))
    elif rule_id in {"crypto.api.c.gmssl.sm2_ecdh", "crypto.api.c.gmssl.sm2_key_exchange"}:
        if "key_exchange" in hit.symbol and "confirm" not in hit.symbol:
            _add(judgement, "is_initiator", _argument(hit, 0))
        judgement.note(f"符号 {hit.symbol} 属于 SM2 密钥建立族，与签名/公钥加密互斥")
    elif rule_id == "crypto.api.c.gmssl.sm3_pbkdf2":
        _add(judgement, "iterations", _argument(hit, 4))
        _add(judgement, "key_length", _argument(hit, 5))
        judgement.parameters.append(
            ExtractedParameter(name="kdf", value="pbkdf2", kind=ArgumentKind.CONSTANT)
        )
        judgement.parameters.append(
            ExtractedParameter(name="prf", value="sm3", kind=ArgumentKind.CONSTANT)
        )
    elif rule_id.startswith("crypto.api.c.gmssl.sm4"):
        _gmssl_sm4_context(hit, judgement)
    elif rule_id.startswith("crypto.api.c.gmssl.sm9"):
        _gmssl_sm9_context(hit, judgement, rule_id)
    elif rule_id.startswith("crypto.api.c.gmssl.zuc"):
        _gmssl_zuc_context(hit, judgement)
    elif rule_id == "crypto.api.c.gmssl.x509_cert":
        judgement.parameters.append(
            ExtractedParameter(
                name="certificate_evidence",
                value="gmssl_x509_api",
                kind=ArgumentKind.CONSTANT,
            )
        )
        judgement.note("证书调用只证明代码调用了 GmSSL X.509 API，不证明证书链校验通过")


_JAVA_SIGNATURE_NAMES = {
    "sm2": "sm2",
    "ed25519": "ed25519",
    "ed448": "ed448",
    "rsa": "rsa",
    "ecdsa": "ec",
}


def _java_signature_algorithm(raw: object) -> tuple[str | None, str | None]:
    text = str(raw).replace("-", "").replace("_", "").lower()
    if "sm2" in text:
        return ("sm3" if "sm3" in text else None), "sm2"
    if "ed448" in text:
        return None, "ed448"
    if "ed25519" in text:
        return None, "ed25519"
    if "withrsa" in text or text in {"rsa", "rsassa-pss"} or "rsapss" in text:
        digest = text.split("with", 1)[0] if "with" in text else ""
        return (_digest(digest) if digest and digest != "rsa" else None), "rsa"
    if "withecdsa" in text or text in {"ec", "ecdsa"}:
        digest = text.split("with", 1)[0] if "with" in text else ""
        return (_digest(digest) if digest else None), "ec"
    if "withdsa" in text or text == "dsa":
        digest = text.split("with", 1)[0] if "with" in text else ""
        return (_digest(digest) if digest else None), "dsa"
    return None, None


def _java_key_algorithm(raw: object) -> str | None:
    text = str(raw).upper().replace("_", "").replace("-", "")
    if text.startswith("PBKDF2"):
        return "pbkdf2"
    if text.startswith("Hmac") or text.startswith("HMAC"):
        return _java_mac_algorithm(raw)
    mapping = {
        "RSA": "rsa",
        "EC": "ec",
        "ECDH": "ecdh",
        "ECDSA": "ec",
        "DSA": "dsa",
        "DH": "dh",
        "DIFFIEHELLMAN": "dh",
        "X25519": "x25519",
        "X448": "x448",
        "ED25519": "ed25519",
        "ED448": "ed448",
        "SM2": "sm2",
        "AES": "aes",
        "DESEDE": "3des",
        "DES": "des",
        "SM4": "sm4",
    }
    return mapping.get(text)


def _java_mac_algorithm(raw: object) -> str | None:
    text = str(raw).upper().replace("_", "").replace("-", "")
    if text.startswith(("HMAC", "HMAC")):
        digest = text[4:]
        mapped = _digest(digest) if digest else None
        return (
            f"hmac-{mapped}"
            if mapped and mapped in {"sha1", "sha256", "sha384", "sha512", "md5"}
            else None
        )
    if text == "SM3":
        return "sm3-hmac"
    if text == "POLY1305":
        return "poly1305"
    return None


def _java_cipher_mode(arg: CallArgument | None) -> str | None:
    if arg is None:
        return None
    text = _last(_raw(arg) if _raw(arg) is not None else arg.text).lower()
    if "encrypt_mode" in text or text == "1":
        return "encrypt"
    if "decrypt_mode" in text or text == "2":
        return "decrypt"
    return None


def _java_boolean_mode(arg: CallArgument | None) -> str | None:
    raw = _raw(arg)
    if isinstance(raw, bool):
        return "encrypt" if raw else "decrypt"
    return None


def _return_string(value: object, _ignored: object = None) -> str:
    return str(value)


def _java_cipher_algorithm(raw: object) -> str | None:
    arg = CallArgument(position=0, kind=ArgumentKind.CONSTANT, text=str(raw), value=str(raw))
    algorithm = _cipher(arg).get("algorithm")
    return str(algorithm) if algorithm else None


def _java_cipher_usage(judgement: _Judgement, mode: str | None) -> None:
    if mode not in {"encrypt", "decrypt"} or judgement.algorithm == "unknown":
        return
    if judgement.algorithm == "rsa":
        judgement.usage = (
            UsageType.PUBLIC_KEY_ENCRYPTION
            if mode == "encrypt"
            else UsageType.PUBLIC_KEY_DECRYPTION
        )
        return
    if judgement.algorithm in {"aes", "sm4", "aria", "camellia", "3des", "des", "chacha20"}:
        judgement.usage = (
            UsageType.SYMMETRIC_ENCRYPTION if mode == "encrypt" else UsageType.SYMMETRIC_DECRYPTION
        )


def _java_provider(arg: CallArgument | None) -> tuple[str | None, str | None]:
    if arg is None:
        return None, "调用中未提供 Provider 参数"
    if arg.kind is ArgumentKind.NESTED_CALL and arg.qualified:
        qualified = arg.qualified
        if qualified.endswith("Security.getProvider") and arg.nested:
            return _java_provider(arg.nested[0])
        if qualified.startswith("new "):
            class_name = qualified[4:].rsplit(".", 1)[-1]
            known = {
                "BouncyCastleProvider": "BC",
                "BouncyCastlePQCProvider": "BCPQC",
                "SunJCE": "SunJCE",
                "SunEC": "SunEC",
                "SunRsaSign": "SunRsaSign",
                "SunJSSE": "SunJSSE",
                "SunPKCS11": "SunPKCS11",
            }
            return known.get(class_name), (
                None
                if class_name in known
                else f"自定义 Provider 类 {class_name} 无法映射到标准 Provider 名称"
            )
    raw = _raw(arg)
    if raw is None:
        return None, _unknown_reason(arg)
    name = str(raw).strip()
    known_names = {
        "BC": "BC",
        "BouncyCastle": "BC",
        "BouncyCastleProvider": "BC",
        "BCPQC": "BCPQC",
        "BouncyCastlePQCProvider": "BCPQC",
        "SUN": "SUN",
        "SunJCE": "SunJCE",
        "SunEC": "SunEC",
        "SunRsaSign": "SunRsaSign",
        "SunJSSE": "SunJSSE",
        "SunPKCS11": "SunPKCS11",
    }
    return known_names.get(name), None if name in known_names else f"Provider 名称 {name!r} 未登记"


def _add_unknown_provider(judgement: _Judgement, arg: CallArgument | None, reason: str) -> None:
    judgement.parameters.append(
        ExtractedParameter(
            name="provider",
            kind=arg.kind if arg is not None else ArgumentKind.OMITTED,
            unknown_reason=reason,
        )
    )


def _apply_java_provider(judgement: _Judgement, hit: Hit) -> None:
    arg = _argument(hit, 1)
    if arg is None:
        return
    provider, reason = _java_provider(arg)
    if provider is None:
        judgement.unknown("provider", reason or "Provider 参数无法静态确定")
        _add_unknown_provider(judgement, arg, reason or "Provider 参数无法静态确定")
        return
    _add(
        judgement,
        "provider",
        arg,
        normalise=partial(_return_string, provider),
    )
    judgement.note(
        f"源码明确指定 Provider {provider}；这不证明 Provider 已注册、优先级生效或运行时实现被选中"
    )


def _java_context_algorithm(cls: str, raw: object) -> str | None:
    if cls == "Signature":
        return _java_signature_algorithm(raw)[1]
    if cls == "Cipher":
        return _java_cipher_algorithm(raw)
    if cls == "MessageDigest":
        return _digest(raw)
    if cls == "Mac":
        return _java_mac_algorithm(raw)
    if cls in {
        "KeyAgreement",
        "KeyPairGenerator",
        "KeyFactory",
        "SecretKeyFactory",
        "KeyGenerator",
    }:
        return _java_key_algorithm(raw)
    return None


def _judge_java(rule: RuleDefinition, hit: Hit, judgement: _Judgement) -> None:
    target = hit.symbol.split(".", 1)[-1]
    cls, _, _method = hit.symbol.partition(".")
    if (
        rule.rule_id
        in {
            "crypto.api.java.bouncycastle.oaep_encoding.constructor",
            "crypto.api.java.bouncycastle.oaep_encoding.process_block",
        }
        and judgement.algorithm == "rsa"
    ):
        if not any(parameter.name == "padding" for parameter in judgement.parameters):
            judgement.parameters.append(
                ExtractedParameter(
                    name="padding",
                    value="oaep",
                    kind=ArgumentKind.CONSTANT,
                    expression=hit.symbol,
                )
            )
        judgement.note("OAEPEncoding 是 RSAES-OAEP 方案包装，padding 由 API 名称确定")
    if target == "<init>":
        if cls == "SecretKeySpec":
            algorithm_arg = _argument(hit, len(hit.arguments) - 1) if hit.arguments else None
            algorithm = (
                _java_key_algorithm(_raw(algorithm_arg))
                if _raw(algorithm_arg) is not None
                else None
            )
            if algorithm is not None:
                judgement.algorithm = algorithm
                judgement.note(f"SecretKeySpec 的算法参数为 {_raw(algorithm_arg)!r}")
            else:
                judgement.unknown("algorithm", _unknown_reason(algorithm_arg))
            judgement.operation = OperationType.CONFIGURATION
            return
        if cls in {"CipherInputStream", "CipherOutputStream"}:
            # These wrappers do not choose the underlying Cipher algorithm.
            # Keep algorithm/usage unknown instead of claiming not_applicable.
            judgement.note("流包装器不携带底层 Cipher 的算法；算法需由被包装的 Cipher 变量证明")
            return
        if judgement.algorithm == "unknown":
            judgement.algorithm = NOT_APPLICABLE
        judgement.note("构造器只创建密码对象，不选择算法；算法由后续 getInstance/构造参数决定")
        if cls in {"BouncyCastleProvider", "BouncyCastlePQCProvider"}:
            provider = "BC" if cls == "BouncyCastleProvider" else "BCPQC"
            judgement.parameters.append(
                ExtractedParameter(
                    name="provider",
                    value=provider,
                    kind=ArgumentKind.CONSTANT,
                    expression=cls,
                )
            )
            judgement.note(f"{cls} 构造器证明源码创建了 Provider 对象，不证明它被注册或使用")
        return

    if target == "getInstance":
        _apply_java_provider(judgement, hit)

    factory = _context(hit, 10)
    if factory is not None:
        algorithm = _java_context_algorithm(cls, _raw(factory))
        if algorithm is not None:
            judgement.algorithm = algorithm
            judgement.note(
                f"同一变量上的 {cls}.getInstance 算法参数为 {_raw(factory)!r}，用于本调用"
            )

    if cls == "Security":
        provider_arg = _argument(hit, 0)
        provider_name, reason = _java_provider(provider_arg)
        if provider_name is None:
            judgement.unknown("provider", reason or "Provider 参数无法静态确定")
            _add_unknown_provider(judgement, provider_arg, reason or "Provider 参数无法静态确定")
        else:
            _add(
                judgement,
                "provider",
                provider_arg,
                normalise=partial(_return_string, provider_name),
            )
            judgement.note(f"Security API 参数解析为 Provider {provider_name}")
        judgement.operation = OperationType.CONFIGURATION
        judgement.algorithm = NOT_APPLICABLE
        return
    if cls == "SM2Signer" and target == "generateSignature":
        judgement.operation = OperationType.SIGN
    elif cls == "SM2Signer" and target == "verifySignature":
        judgement.operation = OperationType.VERIFY
    elif cls == "SM3Digest" and target == "doFinal":
        judgement.operation = OperationType.HASH

    if cls == "Signature":
        if target == "getInstance":
            raw = _raw(_argument(hit, 0))
            digest, algorithm = _java_signature_algorithm(raw) if raw is not None else (None, None)
            if algorithm is None:
                judgement.unknown("algorithm", _unknown_reason(_argument(hit, 0)))
            else:
                judgement.algorithm = algorithm
                judgement.note(f"Signature.getInstance 的算法参数为 {raw!r}，映射到 {algorithm}")
            if digest:
                _add(judgement, "digest", _argument(hit, 0), normalise=lambda _: digest)
        elif target == "sign":
            judgement.operation = OperationType.SIGN
            judgement.note("Signature.sign 执行签名，不是仅配置")
        elif target == "verify":
            judgement.operation = OperationType.VERIFY
            judgement.note("Signature.verify 执行验签，不是仅配置")
        elif target in {"initSign", "initVerify", "update"}:
            judgement.operation = OperationType.CONFIGURATION
            judgement.note("该方法只配置或喂入数据，不选择 Signature 算法；算法由 getInstance 决定")
    elif cls == "Cipher":
        if target == "getInstance":
            cipher = _cipher(_argument(hit, 0))
            if not cipher:
                judgement.unknown("algorithm", _unknown_reason(_argument(hit, 0)))
            else:
                judgement.algorithm = str(cipher["algorithm"])
                for key in ("mode", "key_size", "padding"):
                    if key in cipher:
                        value = str(cipher[key])
                        _add(
                            judgement,
                            key,
                            _argument(hit, 0),
                            normalise=partial(_return_string, value),
                        )
        elif target == "init":
            judgement.operation = OperationType.CONFIGURATION
            judgement.note("Cipher.init 只配置模式与密钥；算法由 getInstance 决定")
            mode = _java_cipher_mode(_argument(hit, 0))
            if mode:
                _add(judgement, "direction", _argument(hit, 0), normalise=lambda _: mode)
            _java_cipher_usage(judgement, mode)
        elif target in {"doFinal", "update"}:
            mode = _java_cipher_mode(_context(hit, 0)) if hit.context else None
            cipher = _cipher(_context(hit, 10)) if hit.context else {}
            if cipher:
                judgement.algorithm = str(cipher["algorithm"])
                for key in ("mode", "key_size", "padding"):
                    if key in cipher:
                        value = str(cipher[key])
                        _add(
                            judgement,
                            key,
                            _context(hit, 10),
                            normalise=partial(_return_string, value),
                        )
            if mode == "encrypt":
                judgement.operation = OperationType.ENCRYPT
                judgement.note("Cipher.init 的模式为 ENCRYPT_MODE，本次 doFinal/update 记为加密")
            elif mode == "decrypt":
                judgement.operation = OperationType.DECRYPT
                judgement.note("Cipher.init 的模式为 DECRYPT_MODE，本次 doFinal/update 记为解密")
            else:
                judgement.unknown(
                    "operation",
                    "Cipher.doFinal/update 本身不区分加密或解密；未在同一变量上找到 "
                    "Cipher.init(ENCRYPT_MODE/DECRYPT_MODE) 的静态证据",
                )
            if mode:
                _add(judgement, "direction", _context(hit, 0), normalise=lambda _: mode)
            _java_cipher_usage(judgement, mode)
    elif cls == "MessageDigest":
        if target == "getInstance":
            digest = (
                _digest(_raw(_argument(hit, 0))) if _raw(_argument(hit, 0)) is not None else None
            )
            if digest is None:
                judgement.unknown("algorithm", _unknown_reason(_argument(hit, 0)))
            else:
                judgement.algorithm = digest
        elif target == "digest":
            judgement.operation = OperationType.HASH
        elif target == "update":
            judgement.operation = OperationType.CONFIGURATION
            judgement.note("MessageDigest.update 只喂入数据；摘要算法由 getInstance 决定")
    elif cls == "Mac":
        if target == "getInstance":
            algorithm = (
                _java_mac_algorithm(_raw(_argument(hit, 0)))
                if _raw(_argument(hit, 0)) is not None
                else None
            )
            if algorithm is None:
                judgement.unknown("algorithm", _unknown_reason(_argument(hit, 0)))
            else:
                judgement.algorithm = algorithm
        elif target == "doFinal":
            judgement.operation = OperationType.MAC
        elif target in {"init", "update"}:
            judgement.operation = OperationType.CONFIGURATION
    elif cls == "KeyAgreement":
        if target == "getInstance":
            algorithm = (
                _java_key_algorithm(_raw(_argument(hit, 0)))
                if _raw(_argument(hit, 0)) is not None
                else None
            )
            if algorithm is None:
                judgement.unknown("algorithm", _unknown_reason(_argument(hit, 0)))
            else:
                judgement.algorithm = algorithm
        elif target == "doPhase" or target == "generateSecret":
            judgement.operation = OperationType.KEY_EXCHANGE
        elif target == "init":
            judgement.operation = OperationType.CONFIGURATION
    elif cls == "KeyPairGenerator":
        if target == "getInstance":
            algorithm = (
                _java_key_algorithm(_raw(_argument(hit, 0)))
                if _raw(_argument(hit, 0)) is not None
                else None
            )
            if algorithm is None:
                judgement.unknown("algorithm", _unknown_reason(_argument(hit, 0)))
            else:
                judgement.algorithm = algorithm
        elif target == "generateKeyPair":
            judgement.operation = OperationType.KEY_GENERATION
        elif target == "initialize":
            judgement.operation = OperationType.CONFIGURATION
    elif cls == "KeyFactory":
        if target == "getInstance":
            algorithm = (
                _java_key_algorithm(_raw(_argument(hit, 0)))
                if _raw(_argument(hit, 0)) is not None
                else None
            )
            if algorithm is None:
                judgement.unknown("algorithm", _unknown_reason(_argument(hit, 0)))
            else:
                judgement.algorithm = algorithm
        elif target in {"generatePublic", "generatePrivate"}:
            judgement.operation = OperationType.CONFIGURATION
            judgement.note("KeyFactory 的 generatePublic/generatePrivate 只转换已存在的密钥材料")
    elif cls == "SecretKeyFactory":
        if target == "getInstance":
            algorithm = (
                _java_key_algorithm(_raw(_argument(hit, 0)))
                if _raw(_argument(hit, 0)) is not None
                else None
            )
            if algorithm is None:
                judgement.unknown("algorithm", _unknown_reason(_argument(hit, 0)))
            else:
                judgement.algorithm = algorithm
        elif target == "generateSecret":
            if judgement.algorithm in {"pbkdf2", "scrypt"}:
                judgement.usage = UsageType.KDF
                judgement.operation = OperationType.KDF
            else:
                judgement.operation = OperationType.CONFIGURATION
    elif cls == "KeyGenerator":
        if target == "getInstance":
            algorithm = (
                _java_key_algorithm(_raw(_argument(hit, 0)))
                if _raw(_argument(hit, 0)) is not None
                else None
            )
            if algorithm is None:
                judgement.unknown("algorithm", _unknown_reason(_argument(hit, 0)))
            else:
                judgement.algorithm = algorithm
        elif target == "generateKey":
            judgement.operation = OperationType.KEY_GENERATION
        elif target == "init":
            judgement.operation = OperationType.CONFIGURATION
    elif cls == "SSLContext":
        if target == "getInstance":
            protocol = _raw(_argument(hit, 0))
            if protocol is not None:
                _add(judgement, "protocol", _argument(hit, 0))
            judgement.operation = OperationType.CONFIGURATION
        elif target == "init":
            judgement.operation = OperationType.CONFIGURATION
    elif cls == "SM2Engine":
        if target == "init":
            mode = _java_boolean_mode(_argument(hit, 0))
            if mode:
                _add(judgement, "direction", _argument(hit, 0), normalise=lambda _: mode)
            judgement.operation = OperationType.CONFIGURATION
        elif target == "processBlock":
            mode = _java_boolean_mode(_context(hit, 0)) if hit.context else None
            if mode == "encrypt":
                judgement.operation = OperationType.ENCRYPT
                judgement.usage = UsageType.PUBLIC_KEY_ENCRYPTION
                judgement.note("SM2Engine.init 的布尔参数为 true，processBlock 记为 SM2 公钥加密")
            elif mode == "decrypt":
                judgement.operation = OperationType.DECRYPT
                judgement.usage = UsageType.PUBLIC_KEY_DECRYPTION
                judgement.note("SM2Engine.init 的布尔参数为 false，processBlock 记为 SM2 公钥解密")
            else:
                judgement.unknown(
                    "operation",
                    "SM2Engine.processBlock 本身不区分加密或解密；未找到同一变量上的 init 布尔参数",
                )
    elif cls == "GCMBlockCipher":
        if target == "processBlock":
            mode = _java_boolean_mode(_context(hit, 0)) if hit.context else None
            if mode == "encrypt":
                judgement.operation = OperationType.ENCRYPT
                judgement.note("GCMBlockCipher.init 的布尔参数为 true，processBlock 记为加密")
            elif mode == "decrypt":
                judgement.operation = OperationType.DECRYPT
                judgement.note("GCMBlockCipher.init 的布尔参数为 false，processBlock 记为解密")
            else:
                judgement.unknown(
                    "operation",
                    "GCMBlockCipher.processBlock 本身不区分加密或解密；"
                    "未找到同一变量上的 init 布尔参数",
                )
    elif cls == "SecureRandom":
        if target == "nextBytes" or target == "generateSeed":
            judgement.operation = OperationType.RANDOM
        elif target == "setSeed":
            judgement.operation = OperationType.CONFIGURATION


def _judge(rule: RuleDefinition, hit: Hit) -> _Judgement:
    judgement = _base(rule, hit)
    if rule.language.value == "python":
        _judge_python(rule, hit, judgement)
    elif rule.language.value == "java":
        _judge_java(rule, hit, judgement)
    else:
        _judge_c(rule, hit, judgement)
    return judgement


def evaluate_semantics(
    rule: RuleDefinition,
    hit: Hit,
    *,
    confidence: ConfidenceLevel,
    status: FindingStatus,
    evidence_types: tuple[EvidenceType, ...],
    parse_ok: bool,
) -> SemanticEvidence:
    """Produce the semantic part of a finding from one parsed rule hit."""
    judgement = _judge(rule, hit)
    unknown_fields = set(judgement.unknown_fields)
    if judgement.algorithm == "unknown":
        unknown_fields.add("algorithm")
    elif judgement.algorithm == NOT_APPLICABLE:
        unknown_fields.discard("algorithm")
    if judgement.usage is UsageType.UNKNOWN:
        unknown_fields.add("usage")
    if judgement.operation is OperationType.UNKNOWN:
        unknown_fields.add("operation")
    if not parse_ok:
        unknown_fields.add("source_parse")

    limitations = [*rule.limitations, STATIC_RUNTIME_LIMITATION]
    if hit.degraded_reason:
        limitations.append(hit.degraded_reason)
    for parameter in judgement.parameters:
        if parameter.unknown_reason:
            limitations.append(f"{parameter.name}: {parameter.unknown_reason}")

    return SemanticEvidence(
        algorithm=judgement.algorithm,
        usage=judgement.usage,
        operation=judgement.operation,
        parameters=tuple(judgement.parameters),
        basis=tuple(judgement.basis),
        limitations=tuple(dict.fromkeys(limitations)),
        unknown_fields=tuple(sorted(unknown_fields)),
        confidence_level=confidence,
        finding_status=status,
        review_status=ReviewStatus.NEEDS_REVIEW if unknown_fields else ReviewStatus.UNREVIEWED,
        evidence_types=evidence_types,
    )
