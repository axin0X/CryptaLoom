"""C / C++ detector: Tree-sitter call matching.

The properties under test are the ones a regex scanner cannot provide: a call is
a syntax node, so a comment, a string, a prototype and a struct field that reuse
a symbol name are all different node types and none of them is a call.

The known limits are asserted too, so they cannot silently change: object-like
macro aliases are not expanded (function-like single-call macros are, with a
provenance note), and a call inside a dead ``#if 0`` branch is dropped. Unknown
conditions stay active so the remaining behaviour is recorded, not guessed.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from cryptaloom.core.enums import MatchKind, SourceLanguage
from cryptaloom.core.models import RuleDefinition
from cryptaloom.detection.c_detector import detect_c


def _rule(
    symbols: tuple[str, ...],
    rule_id: str = "crypto.api.demo.check",
    include_hints: tuple[str, ...] = (),
) -> RuleDefinition:
    return RuleDefinition.model_validate(
        {
            "rule_id": rule_id,
            "rule_version": 1,
            "rule_type": "api_detection",
            "language": SourceLanguage.C,
            "symbols": list(symbols),
            "match_kind": MatchKind.CALL,
            "include_hints": list(include_hints),
            "evidence_requirements": ["AST_CALL"],
            "limitations": ["demo only"],
            "references": [{"identifier": "DEMO-1", "title": "demo"}],
            "tests": {"positive": ["p"], "negative": ["n"], "boundary": ["b"]},
        }
    )


def _detect(
    source: str,
    *symbols: str,
    language: SourceLanguage = SourceLanguage.C,
    header: bool = False,
    include_hints: tuple[str, ...] = (),
):
    return detect_c(
        textwrap.dedent(source),
        [_rule(tuple(symbols), include_hints=include_hints)],
        language,
        header=header,
    )


def _type_rule(symbols: tuple[str, ...], rule_id: str = "crypto.api.demo.type") -> RuleDefinition:
    return RuleDefinition.model_validate(
        {
            "rule_id": rule_id,
            "rule_version": 1,
            "rule_type": "api_detection",
            "language": SourceLanguage.CPP,
            "symbols": list(symbols),
            "match_kind": MatchKind.TYPE_REFERENCE,
            "semantic": {"algorithm": "unknown", "usage": "unknown"},
            "confidence_requirement": "C1",
            "evidence_requirements": ["TYPE_REFERENCE"],
            "limitations": ["type only"],
            "references": [{"identifier": "DEMO-1", "title": "demo"}],
            "tests": {"positive": ["p"], "negative": ["n"], "boundary": ["b"]},
        }
    )


def _detect_type(source: str, *symbols: str):
    return detect_c(
        textwrap.dedent(source),
        [_type_rule(tuple(symbols))],
        SourceLanguage.CPP,
    )


class TestIncludeHintGate:
    """Generic C names stay scoped to the library the file actually includes."""

    def test_matching_include_keeps_the_hit(self) -> None:
        result = _detect(
            """
            #include <nettle/sha2.h>
            void f(void) { sha256_init(&ctx); }
            """,
            "sha256_init",
            include_hints=("nettle/",),
        )
        assert [hit.symbol for hit in result.hits] == ["sha256_init"]

    def test_foreign_or_missing_include_suppresses_the_hit(self) -> None:
        no_include = _detect(
            "void f(void) { sha256_init(&ctx); }\n",
            "sha256_init",
            include_hints=("nettle/",),
        )
        foreign_include = _detect(
            """
            #include <openssl/sha.h>
            void f(void) { sha256_init(&ctx); }
            """,
            "sha256_init",
            include_hints=("nettle/",),
        )
        assert no_include.hits == []
        assert foreign_include.hits == []

    def test_rule_without_a_gate_is_unaffected(self) -> None:
        result = _detect(
            """
            #include <openssl/sha.h>
            void f(void) { sha256_init(&ctx); }
            """,
            "sha256_init",
        )
        assert [hit.symbol for hit in result.hits] == ["sha256_init"]


class TestTypeReferenceMatching:
    """C++ type declarations are C1 configuration clues, not calls."""

    def test_using_namespace_qualifies_a_declaration(self) -> None:
        result = _detect_type(
            """
            using namespace Demo;
            void f() { Cipher cipher; }
            """,
            "Demo::Cipher",
        )
        assert [(hit.symbol, hit.line_start) for hit in result.hits] == [("Demo::Cipher", 3)]
        assert result.hits[0].type_reference is True

    def test_enclosing_namespace_qualifies_a_declaration(self) -> None:
        result = _detect_type(
            """
            namespace Demo {
            void f() { Cipher cipher; }
            }
            """,
            "Demo::Cipher",
        )
        assert [hit.symbol for hit in result.hits] == ["Demo::Cipher"]

    def test_auto_make_shared_infers_inner_type(self) -> None:
        result = _detect_type(
            """
            void f() {
            auto rng = std::make_shared<Demo::RNG>();
            auto client = std::make_unique<Demo::Client>();
            }
            """,
            "Demo::RNG",
        )
        assert [hit.symbol for hit in result.hits] == ["Demo::RNG"]

    def test_auto_new_infers_allocated_type(self) -> None:
        result = _detect_type(
            """
            void f() {
            auto* server = new Demo::Server();
            }
            """,
            "Demo::Server",
        )
        assert [hit.symbol for hit in result.hits] == ["Demo::Server"]

    def test_auto_direct_constructor_infers_type(self) -> None:
        result = _detect_type(
            """
            void f() {
            auto server = Demo::Server();
            const auto client = Demo::Client{};
            }
            """,
            "Demo::Server",
        )
        assert [hit.symbol for hit in result.hits] == ["Demo::Server"]

    def test_auto_braced_constructor_infers_type(self) -> None:
        result = _detect_type(
            """
            void f() {
            auto client = Demo::Client{};
            }
            """,
            "Demo::Client",
        )
        assert [hit.symbol for hit in result.hits] == ["Demo::Client"]

    def test_member_call_on_typed_receiver_uses_type_symbol(self) -> None:
        type_rule = _type_rule(("Demo::Signer",))
        call_rule = _rule(("Demo::Signer::sign_message",), rule_id="crypto.api.demo.signer")
        result = detect_c(
            textwrap.dedent(
                """
                void f(Demo::Signer* signer, unsigned char* data, unsigned int len) {
                    signer->sign_message(data, len);
                }
                """
            ),
            [type_rule, call_rule],
            SourceLanguage.CPP,
        )
        symbols = [hit.symbol for hit in result.hits]
        assert "Demo::Signer::sign_message" in symbols
        assert symbols.count("Demo::Signer::sign_message") == 1

    def test_enclosing_namespace_qualifies_local_receiver_type(self) -> None:
        type_rule = _type_rule(("Demo::Signer",))
        call_rule = _rule(("Demo::Signer::sign_message",), rule_id="crypto.api.demo.signer")
        result = detect_c(
            textwrap.dedent(
                """
                namespace Demo {
                void f(unsigned char* data, unsigned int len) {
                    Signer signer;
                    signer.sign_message(data, len);
                }
                }
                """
            ),
            [type_rule, call_rule],
            SourceLanguage.CPP,
        )
        symbols = [hit.symbol for hit in result.hits]
        assert "Demo::Signer::sign_message" in symbols
        assert symbols.count("Demo::Signer::sign_message") == 1

    def test_using_declaration_qualifies_type_reference_and_receiver(self) -> None:
        type_rule = _type_rule(("Demo::Signer",))
        call_rule = _rule(("Demo::Signer::sign_message",), rule_id="crypto.api.demo.signer")
        result = detect_c(
            textwrap.dedent(
                """
                using Demo::Signer;

                void f(unsigned char* data, unsigned int len) {
                    Signer signer;
                    signer.sign_message(data, len);
                }
                """
            ),
            [type_rule, call_rule],
            SourceLanguage.CPP,
        )
        symbols = [hit.symbol for hit in result.hits]
        assert "Demo::Signer" in symbols
        assert "Demo::Signer::sign_message" in symbols

    def test_ambiguous_using_declarations_stay_unresolved(self) -> None:
        type_rule = _type_rule(("A::Signer", "B::Signer"))
        call_rule = _rule(
            ("A::Signer::sign_message", "B::Signer::sign_message"),
            rule_id="crypto.api.demo.signer",
        )
        result = detect_c(
            textwrap.dedent(
                """
                using A::Signer;
                using B::Signer;

                void f(unsigned char* data, unsigned int len) {
                    Signer signer;
                    signer.sign_message(data, len);
                }
                """
            ),
            [type_rule, call_rule],
            SourceLanguage.CPP,
        )
        assert result.hits == []

    def test_member_call_on_unknown_receiver_does_not_invent_type(self) -> None:
        type_rule = _type_rule(("Demo::Signer",))
        call_rule = _rule(("Demo::Signer::sign_message",), rule_id="crypto.api.demo.signer")
        result = detect_c(
            textwrap.dedent(
                """
                void f(Other* other, unsigned char* data, unsigned int len) {
                    other->sign_message(data, len);
                }
                """
            ),
            [type_rule, call_rule],
            SourceLanguage.CPP,
        )
        assert result.hits == []

    def test_member_call_on_range_for_receiver_uses_type_symbol(self) -> None:
        type_rule = _type_rule(("Demo::Signer",))
        call_rule = _rule(("Demo::Signer::sign_message",), rule_id="crypto.api.demo.signer")
        result = detect_c(
            textwrap.dedent(
                """
                void f(std::vector<std::unique_ptr<Demo::Signer>>& signers,
                       unsigned char* data, unsigned int len) {
                    for(std::unique_ptr<Demo::Signer>& signer : signers) {
                        signer->sign_message(data, len);
                    }
                }
                """
            ),
            [type_rule, call_rule],
            SourceLanguage.CPP,
        )
        symbols = [hit.symbol for hit in result.hits]
        assert "Demo::Signer::sign_message" in symbols
        assert symbols.count("Demo::Signer::sign_message") == 1

    def test_lambda_capture_reads_outer_receiver_type(self) -> None:
        type_rule = _type_rule(("Demo::Signer",))
        call_rule = _rule(("Demo::Signer::sign_message",), rule_id="crypto.api.demo.signer")
        result = detect_c(
            textwrap.dedent(
                """
                void f(Demo::Signer* signer, unsigned char* data, unsigned int len) {
                    auto cb = [&]() { signer->sign_message(data, len); };
                }
                """
            ),
            [type_rule, call_rule],
            SourceLanguage.CPP,
        )
        symbols = [hit.symbol for hit in result.hits]
        assert "Demo::Signer::sign_message" in symbols

    def test_lambda_local_shadow_does_not_reuse_outer_receiver(self) -> None:
        type_rule = _type_rule(("Demo::Signer",))
        call_rule = _rule(("Demo::Signer::sign_message",), rule_id="crypto.api.demo.signer")
        result = detect_c(
            textwrap.dedent(
                """
                void f(Demo::Signer* signer, unsigned char* data, unsigned int len) {
                    auto cb = [&](Other* signer) { signer->sign_message(data, len); };
                }
                """
            ),
            [type_rule, call_rule],
            SourceLanguage.CPP,
        )
        symbols = [hit.symbol for hit in result.hits]
        assert "Demo::Signer::sign_message" not in symbols

    def test_arbitrary_factory_does_not_imply_template_type(self) -> None:
        result = _detect_type(
            """
            void f() {
            auto value = make<Demo::RNG>();
            }
            """,
            "Demo::RNG",
        )
        assert result.hits == []

    def test_nested_namespace_falls_back_to_outer_scope(self) -> None:
        result = _detect_type(
            """
            namespace Demo {
            namespace Inner {
            void f() { Cipher cipher; }
            }
            }
            """,
            "Demo::Cipher",
        )
        assert [hit.symbol for hit in result.hits] == ["Demo::Cipher"]

    def test_qualified_declaration_matches_exactly(self) -> None:
        result = _detect_type("void f() { Demo::Cipher cipher; }\n", "Demo::Cipher")
        assert [hit.symbol for hit in result.hits] == ["Demo::Cipher"]

    def test_template_argument_is_visible(self) -> None:
        result = _detect_type(
            "void f() { std::unique_ptr<Demo::Cipher> cipher; }\n",
            "Demo::Cipher",
        )
        assert [hit.symbol for hit in result.hits] == ["Demo::Cipher"]

    def test_local_class_shadows_the_imported_name(self) -> None:
        result = _detect_type(
            """
            using namespace Demo;
            class Cipher {};
            void f() { Cipher cipher; }
            """,
            "Demo::Cipher",
        )
        assert result.hits == []

    def test_ambiguous_using_namespaces_do_not_guess(self) -> None:
        result = _detect_type(
            """
            using namespace Demo;
            using namespace Other;
            void f() { Cipher cipher; }
            """,
            "Demo::Cipher",
            "Other::Cipher",
        )
        assert result.hits == []

    def test_dead_branch_is_ignored(self) -> None:
        result = _detect_type(
            """
            void f() {
            #if 0
                Demo::Cipher cipher;
            #endif
            }
            """,
            "Demo::Cipher",
        )
        assert result.hits == []


class TestCallMatching:
    def test_direct_call_is_found(self) -> None:
        result = _detect("void f(void) { Demo_SignInit(ctx); }\n", "Demo_SignInit")
        assert [hit.symbol for hit in result.hits] == ["Demo_SignInit"]
        assert result.parse_ok

    def test_line_numbers_are_one_based(self) -> None:
        source = """
            void f(void) {
                Demo_SignInit(ctx);
            }
        """
        # textwrap.dedent keeps the leading newline, so the call is on line 3.
        assert _detect(source, "Demo_SignInit").hits[0].line_start == 3

    def test_every_call_site_is_reported(self) -> None:
        source = """
            void f(void) {
                Demo_SignInit(a);
                Demo_SignInit(b);
            }
        """
        assert len(_detect(source, "Demo_SignInit").hits) == 2

    def test_member_call_is_found_through_field_expression(self) -> None:
        result = _detect("void f(void) { obj->Demo_SignInit(ctx); }\n", "Demo_SignInit")
        assert [hit.symbol for hit in result.hits] == ["Demo_SignInit"]

    def test_cpp_namespace_call_resolves_to_the_function_name(self) -> None:
        result = _detect(
            "void f() { demo::Demo_SignInit(ctx); }\n",
            "Demo_SignInit",
            language=SourceLanguage.CPP,
        )
        assert [hit.symbol for hit in result.hits] == ["Demo_SignInit"]

    def test_substring_does_not_match(self) -> None:
        result = _detect("void f(void) { Demo_SignInit_extra(ctx); }\n", "Demo_SignInit")
        assert result.hits == []

    def test_case_difference_does_not_match(self) -> None:
        result = _detect("void f(void) { demo_signinit(ctx); }\n", "Demo_SignInit")
        assert result.hits == []


class TestFalsePositives:
    def test_comment_is_not_a_call(self) -> None:
        source = "/* Demo_SignInit(ctx); */\nvoid f(void) {}\n"
        assert _detect(source, "Demo_SignInit").hits == []

    def test_line_comment_is_not_a_call(self) -> None:
        source = "void f(void) {\n    // Demo_SignInit(ctx);\n}\n"
        assert _detect(source, "Demo_SignInit").hits == []

    def test_string_literal_is_not_a_call(self) -> None:
        source = 'const char *s = "Demo_SignInit(ctx)";\n'
        assert _detect(source, "Demo_SignInit").hits == []

    def test_prototype_is_not_a_call(self) -> None:
        source = "int Demo_SignInit(void *ctx);\n"
        assert _detect(source, "Demo_SignInit").hits == []

    def test_parameter_named_after_the_symbol_is_not_a_call(self) -> None:
        source = "int f(int Demo_SignInit) { return Demo_SignInit; }\n"
        assert _detect(source, "Demo_SignInit").hits == []

    def test_struct_field_named_after_the_symbol_is_not_a_call(self) -> None:
        source = "struct s { int Demo_SignInit; };\n"
        assert _detect(source, "Demo_SignInit").hits == []

    def test_object_like_macro_alias_is_not_expanded(self) -> None:
        """Object-like aliases stay silent: only function-like single-call
        macros are provably expandable (v1.2 hardening)."""
        source = "#define SIGN Demo_SignInit\nvoid f(void) { SIGN(c); }\n"
        assert _detect(source, "Demo_SignInit").hits == []

    def test_indirect_call_has_no_symbol(self) -> None:
        source = """
            static int (*signer)(void *);
            void f(void) { signer(ctx); }
        """
        assert _detect(source, "Demo_SignInit").hits == []


class TestKnownFalsePositiveBoundaries:
    """These are wrong answers the suite records on purpose.

    A preprocessor-free parse cannot know a branch is dead. v0.3 hardening
    evaluates only constant ``#if 0`` / ``#if 1`` conditions and leaves every
    unknown condition active, so the remaining behaviour is visible in the
    test suite and in ``docs/detection-boundaries.md``.
    """

    def test_constant_disabled_branch_is_dropped(self) -> None:
        source = """
            void f(void) {
            #if 0
                Demo_SignInit(ctx);
            #endif
            }
        """
        result = _detect(source, "Demo_SignInit")
        assert result.hits == []
        assert result.parse_ok

    def test_else_branch_of_a_disabled_block_is_kept(self) -> None:
        source = """
            void f(void) {
            #if 0
                Demo_SignInit(dead);
            #else
                Demo_SignInit(live);
            #endif
            }
        """
        result = _detect(source, "Demo_SignInit")
        assert len(result.hits) == 1
        assert result.hits[0].line_start == 6

    def test_nested_constant_branch_is_dropped(self) -> None:
        source = """
            void f(void) {
            #if 1
            #if 0
                Demo_SignInit(dead);
            #endif
                Demo_SignInit(live);
            #endif
            }
        """
        result = _detect(source, "Demo_SignInit")
        assert [hit.line_start for hit in result.hits] == [7]

    def test_unknown_condition_stays_active(self) -> None:
        source = """
            void f(void) {
            #ifdef FEATURE
                Demo_SignInit(ctx);
            #endif
            }
        """
        result = _detect(source, "Demo_SignInit")
        assert len(result.hits) == 1

    def test_else_of_an_unknown_condition_stays_active(self) -> None:
        source = """
            void f(void) {
            #ifdef FEATURE
                Demo_SignInit(ifdef_branch);
            #else
                Demo_SignInit(else_branch);
            #endif
            }
        """
        result = _detect(source, "Demo_SignInit")
        assert [hit.line_start for hit in result.hits] == [4, 6]

    def test_elif_after_a_dead_constant_branch_is_evaluated(self) -> None:
        source = """
            void f(void) {
            #if 0
                Demo_SignInit(dead);
            #elif 1
                Demo_SignInit(live);
            #else
                Demo_SignInit(other);
            #endif
            }
        """
        result = _detect(source, "Demo_SignInit")
        assert [hit.line_start for hit in result.hits] == [6]

    def test_crypto_include_is_recorded_as_a_hint(self) -> None:
        source = """
            #include <openssl/evp.h>
            #include <stdio.h>
            void f(void) { Demo_SignInit(ctx); }
        """
        result = _detect(source, "Demo_SignInit")
        assert result.includes == ("openssl/evp.h",)
        assert result.hits[0].include_hints == ("openssl/evp.h",)

    def test_non_crypto_include_is_not_a_hint(self) -> None:
        source = """
            #include <stdio.h>
            void f(void) { Demo_SignInit(ctx); }
        """
        result = _detect(source, "Demo_SignInit")
        assert result.includes == ()
        assert result.hits[0].include_hints == ()

    def test_function_like_single_call_macro_expands(self) -> None:
        """v1.2 hardening: the call site reports the wrapped symbol with a
        provenance note naming the macro and its #define line."""
        source = """
            #define SIGN(ctx) Demo_SignInit((ctx))
            void f(void) { SIGN(ctx); }
        """
        result = _detect(source, "Demo_SignInit")
        assert [(hit.symbol, hit.line_start) for hit in result.hits] == [("Demo_SignInit", 3)]
        note = result.hits[0].provenance_note
        assert note
        assert "SIGN" in note

    def test_object_like_macro_alias_is_a_miss(self) -> None:
        source = """
            #define SIGN Demo_SignInit
            void f(void) { SIGN(ctx); }
        """
        assert _detect(source, "Demo_SignInit").hits == []


class TestIncludeProvenance:
    def test_quoted_project_harness_reveals_the_crypto_header(self, tmp_path: Path) -> None:
        """A test harness may include the public crypto header on the file's behalf."""
        (tmp_path / "src" / "libsodium" / "include").mkdir(parents=True)
        (tmp_path / "test").mkdir()
        (tmp_path / "src" / "libsodium" / "include" / "sodium.h").write_text(
            "#define SODIUM 1\n", encoding="utf-8"
        )
        (tmp_path / "test" / "cmptest.h").write_text('#include "sodium.h"\n', encoding="utf-8")
        source = tmp_path / "test" / "demo.c"
        source.write_text(
            '#include "cmptest.h"\nvoid f(void) { crypto_aead_encrypt(); }\n',
            encoding="utf-8",
        )

        result = detect_c(
            source.read_text(encoding="utf-8"),
            [_rule(("crypto_aead_encrypt",))],
            SourceLanguage.C,
            source_path="test/demo.c",
            root=tmp_path,
        )

        assert result.includes == ("sodium.h",)
        assert result.hits[0].include_hints == ("sodium.h",)

    def test_a_public_header_is_not_expanded_into_its_compat_branch(self, tmp_path: Path) -> None:
        """A public header may advertise OpenSSL-compatible includes."""
        (tmp_path / "include").mkdir()
        (tmp_path / "include" / "sodium.h").write_text(
            "#include <openssl/ssl.h>\n#define SODIUM 1\n", encoding="utf-8"
        )
        (tmp_path / "cmptest.h").write_text('#include "sodium.h"\n', encoding="utf-8")
        source = tmp_path / "demo.c"
        source.write_text(
            '#include "cmptest.h"\nvoid f(void) { crypto_aead_encrypt(); }\n',
            encoding="utf-8",
        )

        result = detect_c(
            source.read_text(encoding="utf-8"),
            [_rule(("crypto_aead_encrypt",))],
            SourceLanguage.C,
            source_path="demo.c",
            root=tmp_path,
        )

        assert result.includes == ("sodium.h",)

    def test_absolute_or_escaping_include_is_not_read(self, tmp_path: Path) -> None:
        outside = tmp_path.parent / "outside-sodium.h"
        outside.write_text("#define SODIUM 1\n", encoding="utf-8")
        (tmp_path / "demo.c").write_text(
            f'#include "{outside.as_posix()}"\nvoid f(void) {{ crypto_aead_encrypt(); }}\n',
            encoding="utf-8",
        )

        result = detect_c(
            (tmp_path / "demo.c").read_text(encoding="utf-8"),
            [_rule(("crypto_aead_encrypt",))],
            SourceLanguage.C,
            source_path="demo.c",
            root=tmp_path,
        )

        assert result.includes == ()


class TestParseErrors:
    def test_broken_source_is_flagged_but_still_scanned(self) -> None:
        source = "void f(void) { Demo_SignInit(ctx) }\n"  # missing semicolon
        result = _detect(source, "Demo_SignInit")
        assert result.parse_ok is False
        assert result.parse_error
        assert result.error_count == 1

    def test_parse_failure_keeps_the_hits_it_could_read(self) -> None:
        source = """
            void f(void) {
                Demo_SignInit(ctx);
            }
            int broken( {
        """
        result = _detect(source, "Demo_SignInit")
        assert result.parse_ok is False
        assert len(result.hits) == 1

    def test_empty_file_parses_cleanly(self) -> None:
        result = _detect("", "Demo_SignInit")
        assert result.parse_ok
        assert result.hits == []

    def test_conditional_directives_are_blanked_to_recover_a_parse(self) -> None:
        """An ``#ifdef`` inside an if/else chain confuses the grammar.

        Blanking the conditional lines keeps both branches visible and preserves
        line numbers, so the call is recovered, but the result is explicitly
        marked as relaxed rather than passed off as a clean parse.
        """
        source = """
            int f(const char *name) {
                if (!strcmp(name, "sm4")) {
                    return Demo_SignInit(name);
            #ifdef ENABLE_AES
                } else if (!strcmp(name, "aes")) {
                    return Demo_SignInit(name);
            #endif
                }
                return 0;
            }
        """
        result = _detect(source, "Demo_SignInit")
        assert result.parse_ok
        assert result.preprocessor_relaxed is True
        assert [hit.symbol for hit in result.hits] == ["Demo_SignInit", "Demo_SignInit"]
        assert all(hit.preprocessor_relaxed for hit in result.hits)
        assert result.notes
        assert "条件编译" in result.notes[0]


class TestLanguageSelection:
    @pytest.mark.parametrize("language", [SourceLanguage.C, SourceLanguage.CPP])
    def test_both_languages_parse_the_same_call(self, language: SourceLanguage) -> None:
        source = "void f(void) { Demo_SignInit(ctx); }\n"
        result = _detect(source, "Demo_SignInit", language=language)
        assert len(result.hits) == 1

    def test_cpp_templates_do_not_break_the_parser(self) -> None:
        source = """
            #include <vector>
            template <typename T>
            void f(T value) {
                Demo_SignInit(value);
            }
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok
        assert len(result.hits) == 1


class TestHeaderFallbackAndExportMacros:
    """Real headers use ABI markers and class syntax that plain C cannot parse.

    A ``.h`` file is discovered as C because that is the common case. For C++
    projects the detector retries with the C++ grammar only when the C parse
    has errors. Export markers are blanked in the parse view, never in the
    original excerpt, so line numbers and reported text stay honest.
    """

    def test_header_falls_back_to_cpp_for_class_declaration(self) -> None:
        source = """
            template <typename T>
            class Foundation_API Exception {
             public:
              void init(EVP_MD_CTX* ctx) {
                Demo_SignInit(ctx);
              }
            };
        """
        result = _detect(source, "Demo_SignInit", header=True)
        assert result.parse_ok
        assert [hit.symbol for hit in result.hits] == ["Demo_SignInit"]
        assert result.hits[0].line_start == 6

    def test_plain_c_header_stays_on_the_c_grammar(self) -> None:
        source = """
            int digest(EVP_MD_CTX* ctx) {
                Demo_SignInit(ctx);
                return 0;
            }
        """
        result = _detect(source, "Demo_SignInit", header=True)
        assert result.parse_ok
        assert len(result.hits) == 1

    def test_c_source_does_not_silently_fall_back_to_cpp(self) -> None:
        source = "template <typename T> class Exception { public: void f(); };\n"
        result = _detect(source, "Demo_SignInit", header=False)
        assert result.parse_ok is False

    def test_cpp_source_export_macro_is_blanked(self) -> None:
        source = """
            Crypto_API int digest(EVP_MD_CTX* ctx) {
                Demo_SignInit(ctx);
                return 0;
            }
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok
        assert len(result.hits) == 1

    def test_deprecation_annotation_is_blanked(self) -> None:
        source = """
            [[nodiscard]] POCO_DEPRECATED("use new_api()")
            EVP_PKEY* legacy(void);
        """
        result = _detect(
            source,
            "Demo_SignInit",
            language=SourceLanguage.CPP,
            header=True,
        )
        assert result.parse_ok

    def test_export_macro_definition_is_not_rewritten(self) -> None:
        source = """
            #define Foundation_API __declspec(dllexport)
            class Foundation_API Exception {
             public:
              void init(EVP_MD_CTX* ctx) { Demo_SignInit(ctx); }
            };
        """
        result = _detect(source, "Demo_SignInit", header=True)
        assert result.parse_ok
        assert len(result.hits) == 1
        assert result.hits[0].excerpt == "void init(EVP_MD_CTX* ctx) { Demo_SignInit(ctx); }"

    def test_export_markers_do_not_hide_a_crypto_call(self) -> None:
        source = """
            Crypto_API int digest(EVP_MD_CTX* ctx) {
                Demo_SignInit(ctx);
                return 0;
            }
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert [hit.symbol for hit in result.hits] == ["Demo_SignInit"]
        assert "Demo_SignInit" in result.hits[0].excerpt

    def test_deprecation_word_in_a_preprocessor_condition_is_untouched(self) -> None:
        source = """
            #if defined(POCO_TEST_DEPRECATED)
            int f(void);
            #endif
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok

    def test_standalone_declaration_macro_is_blanked(self) -> None:
        source = """
            POCO_APP_MAIN(DemoApp)
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok

    def test_exception_macro_inside_namespace_is_blanked(self) -> None:
        source = """
            namespace demo {
            POCO_IMPLEMENT_EXCEPTION(DemoException, BaseException, "demo")
            }
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok

    def test_extern_c_block_is_normalised_for_cpp_headers(self) -> None:
        source = """
            EXTERN_C_BEGIN
            int digest(EVP_MD_CTX* ctx) {
                Demo_SignInit(ctx);
                return 0;
            }
            EXTERN_C_END
        """
        result = _detect(source, "Demo_SignInit", header=True)
        assert result.parse_ok
        assert len(result.hits) == 1

    def test_extern_template_declaration_is_blanked(self) -> None:
        source = """
            extern template class Demo<int>;
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok

    def test_namespace_begin_end_macros_are_normalised(self) -> None:
        source = """
            CPPTRACE_BEGIN_NAMESPACE
            struct Demo {
                static void init(EVP_MD_CTX* ctx) { Demo_SignInit(ctx); }
            };
            CPPTRACE_END_NAMESPACE
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok
        assert len(result.hits) == 1

    def test_attribute_macro_is_blanked(self) -> None:
        source = """
            QUILL_NODISCARD int digest(EVP_MD_CTX* ctx) {
                Demo_SignInit(ctx);
                return 0;
            }
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok
        assert len(result.hits) == 1

    def test_export_suffix_marker_is_blanked(self) -> None:
        source = """
            struct CPPTRACE_EXPORT Demo {
                static void init(EVP_MD_CTX* ctx) { Demo_SignInit(ctx); }
            };
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok
        assert len(result.hits) == 1

    def test_value_ending_in_attribute_suffix_is_not_blanked(self) -> None:
        source = """
            enum Flags {
                FN_NOEXCEPT = 256,
                KW_NOEXCEPT,
            };
            int read_flags(void) { return FN_NOEXCEPT; }
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok

    def test_windows_attribute_constant_is_not_blanked(self) -> None:
        source = """
            int inspect(void) {
                WIN32_FILE_ATTRIBUTE_DATA data;
                return FILE_ATTRIBUTE_NORMAL;
            }
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok

    def test_export_marker_as_macro_argument_is_not_blanked(self) -> None:
        source = """
            POCO_DECLARE_EXCEPTION(Zip_API, ZipException, Poco::RuntimeException)
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok

    def test_nested_namespace_alias_is_normalised(self) -> None:
        source = """
            namespace Poco::ActiveRecord {
            struct Demo {
                void init(EVP_MD_CTX* ctx) { Demo_SignInit(ctx); }
            };
            }
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok
        assert len(result.hits) == 1

    def test_calling_convention_annotation_is_blanked(self) -> None:
        source = """
            extern "C" FILE * __cdecl demo_file(void) {
                Demo_SignInit(nullptr);
                return 0;
            }
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok
        assert len(result.hits) == 1

    def test_namespace_call_macros_are_normalised(self) -> None:
        source = """
            NAMESPACE_BEGIN(CryptoPP)
            class Demo {
                static void init(EVP_MD_CTX* ctx) { Demo_SignInit(ctx); }
            };
            NAMESPACE_END
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok
        assert len(result.hits) == 1

    def test_library_declaration_macros_are_normalised(self) -> None:
        source = """
            BOTAN_PUBLIC_API(2, 8) const char* botan_error_description(int err);
            BOTAN_FORCE_INLINE int digest(EVP_MD_CTX* ctx) {
                Demo_SignInit(ctx);
                return 0;
            }
            class CRYPTOPP_NO_VTABLE Demo {
                CRYPTOPP_STATIC_CONSTEXPR const char* name() { return "demo"; }
            };
            BOTAN_DEPRECATED_HEADER("olds.h")
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok
        assert len(result.hits) == 1

    def test_openssl_and_wolfssl_annotations_are_normalised(self) -> None:
        source = """
            __owur int digest(EVP_MD_CTX* ctx);
            OSSL_DEPRECATEDIN_3_0 int legacy(void);
            WOLFSSL_LOCAL void wolf_demo(void);
            XALIGNED(8) unsigned char data[16];
            NON_EMPTY_TRANSLATION_UNIT
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok

    def test_cryptopp_declaration_macros_are_normalised(self) -> None:
        source = """
            class CRYPTOPP_DLL Demo {
            public:
                void init(EVP_MD_CTX* ctx) { Demo_SignInit(ctx); }
            };
            CRYPTOPP_ALIGN_DATA(16) static const unsigned char table[4] = {0};
            CRYPTOPP_DEFINE_NAME_STRING(ValueNames)
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok
        assert len(result.hits) == 1

    def test_botan_declaration_macros_are_normalised(self) -> None:
        source = """
            BOTAN_EARLY_INIT(101) int g_mlock_allocator;
            BOTAN_FUTURE_EXPLICIT Demo();
            BOTAN_FN_ISA_AVX512 void fast_path(void);
        """
        result = _detect(source, "Demo_SignInit", language=SourceLanguage.CPP)
        assert result.parse_ok
