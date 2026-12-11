"""Pruebas de la configuracion de la UI local (Fase 7, T1): casos 1 a 7 del plan
docs/plans/2026-11-30-fase7-ui-local.md. Constantes atadas a install.ps1, `level`, `aliases` y `plans_dir`
frente a las referencias independientes (aliases_ref, plans_ref), sin eco del valor, forma y serializacion.
Sin PowerShell: solo biblioteca estandar.
"""

import hashlib
import inspect
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import aliases_ref as ar  # noqa: E402
import levels_ref as lr  # noqa: E402
import names as nm  # noqa: E402
import plans_ref as pr  # noqa: E402
import ui_config as uc  # noqa: E402

PATHS = [p for p in pr.managed_paths()]
ROLES = uc.read_manifest()[0]


def script_values(text=None):
    """Las ocho constantes de ui_config tal como las trae install.ps1 (mismo formato que uc.CONSTANTS)."""
    text = lr.script_text() if text is None else text.replace("\r\n", "\n")
    alias = re.findall(r"\[regex\]::IsMatch\(\$value, '([^']*)', \$opts\)", text)
    if len(alias) != 1:
        raise ValueError("debe haber una sola comprobacion de forma del alias")
    allowed = re.search(r"^\$AllowedPattern = '[^']*\(\?!\(([^)]*)\)\\\.\)", text, re.M)
    if allowed is None:
        raise ValueError("no se encontro $AllowedPattern")
    devices = []
    for token in allowed.group(1).split("|"):
        if token.endswith("[0-9]"):
            devices += [token[:-5] + str(i) for i in range(10)]
        else:
            devices.append(token)
    default, pattern, max_length = pr.script_constants(text)
    cfg = re.findall(r"^\$ConfigMaxBytes = ([0-9]+)$", text, re.M)
    if len(cfg) != 1:
        raise ValueError("debe haber una sola linea $ConfigMaxBytes")
    return {
        "ALIAS_PATTERN": alias[0],
        "RESERVED_ALIASES": tuple(lr.read_ps_list("ReservedAliases", text)),
        "YAML_WORDS": tuple(lr.read_ps_list("YamlWords", text)),
        "DEVICE_NAMES": tuple(devices),
        "PLANS_DIR_DEFAULT": default,
        "PLANS_DIR_PATTERN": pattern,
        "PLANS_DIR_MAX_LENGTH": max_length,
        "CONFIG_MAX_BYTES": int(cfg[0]),
    }


def type_marker_from_script(text=None):
    """La cadena que Test-TextHasTypeKey de install.ps1 busca con IndexOf ordinal."""
    text = lr.script_text() if text is None else text.replace("\r\n", "\n")
    body = re.search(r"^function Test-TextHasTypeKey\b.*?^}", text, re.M | re.S)
    if body is None:
        raise ValueError("no se encontro Test-TextHasTypeKey")
    found = re.findall(r"\.IndexOf\('([^']*)', \[System\.StringComparison\]::Ordinal\)",
                       body.group(0))
    if len(found) != 1:
        raise ValueError("Test-TextHasTypeKey debe tener un solo IndexOf ordinal")
    return found[0]


def module_values():
    return {name: getattr(uc, name) for name in script_values()}


def tie_problems(text=None):
    """Nombres de las constantes de ui_config que difieren de install.ps1 (o de `text`)."""
    want = script_values(text)
    have = module_values()
    return sorted(k for k in want if want[k] != have[k])


def verdict_problems(data):
    return uc.validate_config(data, ROLES, PATHS)


class Constants(unittest.TestCase):
    """Caso 1."""

    def test_case1_the_eight_constants_equal_install_ps1(self):
        self.assertEqual(tie_problems(), [])

    def test_case1_there_are_exactly_eight_constants(self):
        self.assertEqual(sorted(script_values()), sorted(uc.CONSTANT_NAMES))
        self.assertEqual(len(uc.CONSTANT_NAMES), 8)

    def test_case1_expected_literals(self):
        self.assertEqual(uc.CONFIG_MAX_BYTES, 65536)
        self.assertEqual(uc.PLANS_DIR_DEFAULT, "docs/plans")
        self.assertEqual(uc.PLANS_DIR_MAX_LENGTH, 64)

    def test_case1_a_diverging_constant_makes_the_tie_fail(self):
        text = lr.script_text()
        mutations = [
            ("$ConfigMaxBytes = 65536", "$ConfigMaxBytes = 65537"),
            ("$PlansDirMaxLength = 64", "$PlansDirMaxLength = 63"),
            ("$PlansDirDefault = 'docs/plans'", "$PlansDirDefault = 'docs/planes'"),
            ("{0,31}(/", "{0,30}(/"),
            ("IsMatch($value, '^[a-z][a-z0-9_-]{0,63}\\z'", "IsMatch($value, '^[a-z][a-z0-9_-]{0,62}\\z'"),
            ("'explore', ", ""),
            ("'false', ", ""),
            ("(con|prn|", "(con|"),
        ]
        names_hit = set()
        for old, new in mutations:
            with self.subTest(old=old):
                self.assertEqual(text.count(old) >= 1, True)
                hit = tie_problems(text.replace(old, new, 1))
                self.assertNotEqual(hit, [])
                names_hit.update(hit)
        self.assertEqual(names_hit, set(uc.CONSTANT_NAMES))

    def test_case1_type_marker_equals_the_one_test_texthastypekey_looks_for(self):
        self.assertEqual(uc.TYPE_MARKER, type_marker_from_script())
        self.assertEqual(uc.TYPE_MARKER, "__type")

    def test_case1_a_diverging_script_marker_fails_the_tie(self):
        text = lr.script_text()
        mutated = text.replace(".IndexOf('__type',", ".IndexOf('__tipo',", 1)
        self.assertNotEqual(mutated, text)
        self.assertNotEqual(type_marker_from_script(mutated), uc.TYPE_MARKER)

    def test_case1_the_type_marker_reader_fails_if_the_function_is_missing(self):
        with self.assertRaises(ValueError):
            type_marker_from_script(lr.script_text().replace("function Test-TextHasTypeKey", "function Otra"))

    def test_case1_roles_come_from_the_manifest_and_equal_the_other_sources(self):
        roles, paths = uc.read_manifest()
        self.assertEqual(sorted(roles), nm.ROLES)
        self.assertEqual(sorted(roles), sorted(lr.read_ps_list("AliasRoles")))
        self.assertEqual(paths, PATHS)
        self.assertIn("rules/agentes.md", paths)

    def test_case1_roles_are_not_duplicated_in_the_module(self):
        with open(os.path.join(ROOT, "tools", "ui_config.py"), "rb") as f:
            text = f.read().decode("ascii").lower()
        for name in list(nm.ROLES) + list(nm.LEGACY):
            self.assertNotIn(name, text)

    def test_case1_module_is_ascii_without_ignorecase_or_test_imports(self):
        with open(os.path.join(ROOT, "tools", "ui_config.py"), "rb") as f:
            text = f.read().decode("ascii")
        self.assertNotIn("re.I", text)
        self.assertNotIn("IGNORECASE", text)
        self.assertNotIn("(?i", text)
        self.assertNotIn("flags=", text)
        self.assertNotRegex(text, r"(?m)^\s*(import|from)\s+(tests|names|aliases_ref|plans_ref|levels_ref)\b")


class Level(unittest.TestCase):
    """Caso 2."""

    def test_case2_valid_levels(self):
        for level in (1, 2, 3, 4, 5):
            with self.subTest(level=level):
                self.assertEqual(verdict_problems({"level": level}), [])

    def test_case2_invalid_levels(self):
        for value in ("3", 3.0, True, False, 0, 6, -1, None, [3], {}, "", 2 ** 70):
            with self.subTest(value=repr(value)):
                self.assertEqual(verdict_problems({"level": value}), [("level", "invalid")])

    def test_case2_absent_level_is_five(self):
        self.assertEqual(verdict_problems({}), [])
        self.assertEqual(uc.effective_level({}), 5)
        self.assertEqual(uc.effective_level({"level": 3}), 3)


class Aliases(unittest.TestCase):
    """Caso 3: el veredicto es el de aliases_ref.validate_table (un caso que pasa y uno que falla por regla)."""

    OTHER = "agents/zeta.md"
    CORPUS = [
        ("vacia", {}),
        ("valida", {nm.PLANNER: "mapa"}),
        ("identidad", {nm.PLANNER: nm.PLANNER}),
        ("nueve", {r: "a-" + str(i) for i, r in enumerate(nm.ROLES)}),
        ("limite 64", {nm.PLANNER: "a" * 64}),
        ("guion bajo", {nm.PLANNER: "a_b-c9"}),
        ("alias casi rol", {nm.PLANNER: nm.PLANNER + "s"}),
        ("alias casi dispositivo", {nm.PLANNER: "con1x"}),
        ("V0 no es objeto", []),
        ("V0 clave desconocida", {"zzz": "mapa"}),
        ("V0 clave anterior", {sorted(nm.LEGACY)[0]: "mapa"}),
        ("V1 numero", {nm.PLANNER: 3}),
        ("V1 nulo", {nm.PLANNER: None}),
        ("V1 lista", {nm.PLANNER: ["mapa"]}),
        ("V2 mayuscula", {nm.PLANNER: "Mapa"}),
        ("V2 empieza por digito", {nm.PLANNER: "1ab"}),
        ("V2 vacio", {nm.PLANNER: ""}),
        ("V2 65", {nm.PLANNER: "a" * 65}),
        ("V2 espacio", {nm.PLANNER: "a b"}),
        ("V2 salto final", {nm.PLANNER: "mapa\n"}),
        ("V2 no ascii", {nm.PLANNER: "maña"}),
        ("V3 casi yes", {nm.PLANNER: "yess"}),
        ("V3 yes", {nm.PLANNER: "yes"}),
        ("V3 null", {nm.PLANNER: "null"}),
        ("V4 con", {nm.PLANNER: "con"}),
        ("V4 com1", {nm.PLANNER: "com1"}),
        ("V4 lpt9", {nm.PLANNER: "lpt9"}),
        ("V5 casi explore", {nm.PLANNER: "explorer"}),
        ("V5 casi plan", {nm.PLANNER: "plans"}),
        ("V5 integrado", {nm.PLANNER: "explore"}),
        ("V5 integrado con guiones", {nm.PLANNER: "general-purpose"}),
        ("V6 otro rol", {nm.PLANNER: nm.QA}),
        ("V6 contiene rol", {nm.PLANNER: nm.QA + "-x"}),
        ("V6 contiene rol al medio", {nm.PLANNER: "x-" + nm.QA + "-y"}),
        ("V7 repetido", {nm.PLANNER: "mapa", nm.QA: "mapa"}),
        ("V8 coincide con el manifiesto", {nm.PLANNER: "zeta"}),
        ("mixta valida", {nm.PLANNER: "mapa", nm.QA: nm.QA}),
    ]

    def paths(self):
        return PATHS + [self.OTHER]

    def test_case3_verdict_equals_the_reference(self):
        for label, table in self.CORPUS:
            with self.subTest(case=label):
                ref = ar.validate_table(table, self.paths())
                got = uc.validate_config({"aliases": table}, ROLES, self.paths())
                self.assertEqual(ref is None, got == [], (ref, got))

    def test_case3_the_corpus_covers_every_rule_both_ways(self):
        verdicts = [ar.validate_table(t, self.paths()) is None for _, t in self.CORPUS]
        self.assertGreaterEqual(verdicts.count(True), 9)
        self.assertGreaterEqual(verdicts.count(False), 25)
        reasons = {r for _, t in self.CORPUS for _, r in uc.validate_config({"aliases": t}, ROLES, self.paths())}
        self.assertEqual(reasons, set(uc.ALIAS_REASONS) - {"type_marker"})

    def test_case3_each_rule_has_its_own_reason(self):
        want = {
            "V1 numero": "not_text", "V2 mayuscula": "bad_shape", "V3 yes": "yaml_word",
            "V4 con": "windows_reserved", "V5 integrado": "builtin_agent", "V6 otro rol": "is_role_name",
            "V6 contiene rol": "contains_role_name", "V7 repetido": "duplicate_alias",
            "V8 coincide con el manifiesto": "manifest_collision", "V0 clave desconocida": "unknown_role",
            "V0 no es objeto": "not_object",
        }
        table = dict(self.CORPUS)
        for label, reason in want.items():
            with self.subTest(case=label):
                problems = uc.validate_config({"aliases": table[label]}, ROLES, self.paths())
                self.assertIn(reason, [r for _, r in problems])

    def test_case3_type_marker_in_an_alias_is_refused_and_near_cases_pass(self):
        for value in ("x__type", "a__type", "mapa__type", "x__type-y"):
            with self.subTest(value=value):
                self.assertEqual(verdict_problems({"aliases": {nm.PLANNER: value}}),
                                 [("aliases." + nm.PLANNER, "type_marker")])
        for value in ("x_type", "type", "x-type", "x_-type"):
            with self.subTest(value=value):
                self.assertEqual(verdict_problems({"aliases": {nm.PLANNER: value}}), [])

    def test_case3_a_str_subclass_is_not_text(self):
        class Sneaky(str):
            def split(self, *args, **kwargs):
                return []

        self.assertEqual(verdict_problems({"aliases": {nm.PLANNER: Sneaky("mapa")}}),
                         [("aliases." + nm.PLANNER, "not_text")])
        self.assertEqual(verdict_problems({"aliases": {nm.PLANNER: Sneaky(nm.QA + "-x")}}),
                         [("aliases." + nm.PLANNER, "not_text")])

    def test_case3_every_alias_is_checked_in_one_pass(self):
        data = {"aliases": {nm.PLANNER: "Bad", nm.QA: 4, nm.DEVELOPER: "explore"}}
        fields = sorted(f for f, _ in verdict_problems(data))
        self.assertEqual(fields, sorted("aliases." + r for r in (nm.PLANNER, nm.QA, nm.DEVELOPER)))

    def test_case3_a_value_equal_to_the_role_is_not_effective(self):
        self.assertEqual(verdict_problems({"aliases": {nm.PLANNER: nm.PLANNER, nm.QA: nm.QA}}), [])


class PlansDir(unittest.TestCase):
    """Caso 4: el veredicto es el de plans_ref.validate_plans_dir con el corpus de la Fase 5."""

    def test_case4_verdict_equals_the_reference(self):
        corpus = pr.PLANS_VALID + pr.PLANS_INVALID + (None, 1, [], {}, True, 2.5)
        for value in corpus:
            with self.subTest(value=repr(value)):
                ref = pr.validate_plans_dir(value)
                got = verdict_problems({"plans_dir": value})
                self.assertEqual(ref is None, got == [], (ref, got))

    def test_case4_absent_and_default_are_valid_and_not_effective(self):
        self.assertEqual(verdict_problems({}), [])
        self.assertEqual(verdict_problems({"plans_dir": "docs/plans"}), [])
        self.assertFalse(uc.plans_dir_effective({}))
        self.assertFalse(uc.plans_dir_effective({"plans_dir": "docs/plans"}))
        self.assertTrue(uc.plans_dir_effective({"plans_dir": "planes"}))

    def test_case4_effective_helpers_say_they_need_a_validated_config(self):
        for fn in (uc.effective_level, uc.plans_dir_effective):
            self.assertIn("validate_config", fn.__doc__)

    def test_case4_type_marker_is_refused_and_near_cases_pass(self):
        for value in ("docs/a__type", "x__type", "a__type/b"):
            with self.subTest(value=value):
                self.assertEqual(verdict_problems({"plans_dir": value}), [("plans_dir", "type_marker")])
        for value in ("docs/a_type", "type", "docs/x-type"):
            with self.subTest(value=value):
                self.assertEqual(verdict_problems({"plans_dir": value}), [])

    def test_case4_a_str_subclass_is_not_text(self):
        class Sneaky(str):
            def split(self, *args, **kwargs):
                return []

        self.assertEqual(verdict_problems({"plans_dir": Sneaky("docs/" + nm.DEVELOPER)}), [("plans_dir", "not_text")])
        self.assertEqual(verdict_problems({"plans_dir": Sneaky("planes")}), [("plans_dir", "not_text")])

    def test_case4_each_rule_has_its_own_reason(self):
        want = {1: "not_text", "A/b": "bad_shape", "a" * 65: "bad_shape", "docs/com1": "windows_reserved",
                "docs/" + nm.DEVELOPER: "contains_role_name", nm.PLANNER + "-planes": "contains_role_name"}
        for value, reason in want.items():
            with self.subTest(value=repr(value)):
                self.assertEqual(verdict_problems({"plans_dir": value}), [("plans_dir", reason)])


class NoEcho(unittest.TestCase):
    """Caso 5."""

    VALUES = ["Zq9Secreto", "secreto-unico-77", "x" * 70, "maña-secreta", "étag", 987654, "docñs/zz"]

    def problems_for(self, value):
        data = {
            "level": value, "plans_dir": value, "aliases": {r: value for r in ROLES},
            "clave-ajena-" + str(value): value,
        }
        data["aliases"]["rol-ajeno-" + str(value)] = value
        return verdict_problems(data)

    def test_case5_no_problem_contains_the_received_value(self):
        for value in self.VALUES:
            with self.subTest(value=repr(value)):
                problems = self.problems_for(value)
                self.assertGreater(len(problems), 5)
                for field, reason in problems:
                    self.assertNotIn(str(value), field)
                    self.assertNotIn(str(value), reason)

    def test_case5_reasons_are_a_closed_list_and_fields_are_closed(self):
        closed = set(uc.ALL_REASONS)
        fields = {"config", "level", "plans_dir", "aliases"} | {"aliases." + r for r in ROLES}
        for value in self.VALUES + [None, True, [], {}]:
            for field, reason in self.problems_for(value):
                self.assertIn(reason, closed)
                self.assertIn(field, fields)

    def test_case5_the_field_names_the_role(self):
        problems = verdict_problems({"aliases": {nm.QA: "Bad"}})
        self.assertEqual(problems, [("aliases." + nm.QA, "bad_shape")])

    def test_case5_reasons_are_plain_ascii_codes(self):
        for reason in uc.ALL_REASONS:
            self.assertRegex(reason, r"^[a-z_]+$")

    def test_case5_validation_does_not_mutate_the_input(self):
        data = {"level": 3, "aliases": {nm.PLANNER: "mapa"}, "plans_dir": "planes"}
        before = json.dumps(data, sort_keys=True)
        verdict_problems(data)
        self.assertEqual(json.dumps(data, sort_keys=True), before)


class Shape(unittest.TestCase):
    """Caso 6."""

    def test_case6_root_must_be_an_object(self):
        for value in ([], "x", 3, None, True, 1.5):
            with self.subTest(value=repr(value)):
                self.assertEqual(verdict_problems(value), [("config", "not_object")])

    def test_case6_unknown_keys(self):
        for key in ("target", "path", "claude_dir", "__type", "Level", "LEVEL", "", "plans-dir"):
            with self.subTest(key=key):
                self.assertEqual(verdict_problems({key: 1}), [("config", "unknown_key")])

    def test_case6_aliases_must_be_an_object(self):
        for value in ([], "x", 3, None, True):
            with self.subTest(value=repr(value)):
                self.assertEqual(verdict_problems({"aliases": value}), [("aliases", "not_object")])

    def test_case6_alias_values_must_be_text(self):
        for value in (3, None, True, ["a"], {"a": 1}, 1.5):
            with self.subTest(value=repr(value)):
                self.assertEqual(verdict_problems({"aliases": {nm.PLANNER: value}}),
                                 [("aliases." + nm.PLANNER, "not_text")])

    def test_case6_unknown_role_key(self):
        self.assertEqual(verdict_problems({"aliases": {"zzz": "mapa"}}), [("aliases", "unknown_role")])
        self.assertEqual(verdict_problems({"aliases": {sorted(nm.LEGACY)[0]: "mapa"}}),
                         [("aliases", "unknown_role")])

    def test_case6_empty_object_is_valid(self):
        self.assertEqual(verdict_problems({}), [])
        self.assertEqual(verdict_problems({"aliases": {}}), [])


class Serialization(unittest.TestCase):
    """Caso 7."""

    FULL = {"plans_dir": "planes", "aliases": {nm.QA: "amigo", nm.PLANNER: "mapa"}, "level": 3}

    def test_case7_ascii_lf_and_final_newline(self):
        out = uc.serialize_config(self.FULL)
        self.assertIsInstance(out, bytes)
        out.decode("ascii")
        self.assertNotIn(b"\r", out)
        self.assertTrue(out.endswith(b"\n"))
        self.assertFalse(out.endswith(b"\n\n"))

    def test_case7_key_order_is_fixed(self):
        out = uc.serialize_config(self.FULL).decode("ascii")
        self.assertLess(out.index('"level"'), out.index('"aliases"'))
        self.assertLess(out.index('"aliases"'), out.index('"plans_dir"'))
        self.assertEqual(list(json.loads(out)), ["level", "aliases", "plans_dir"])

    def test_case7_aliases_are_sorted_by_role(self):
        got = list(json.loads(uc.serialize_config(self.FULL))["aliases"])
        self.assertEqual(got, sorted(got))

    def test_case7_round_trip_is_stable(self):
        for data in (self.FULL, {}, {"level": 5}, {"aliases": {}}, {"plans_dir": "docs/plans"}):
            with self.subTest(data=data):
                first = uc.serialize_config(data)
                back = json.loads(first.decode("ascii"))
                self.assertEqual(uc.serialize_config(back), first)
                self.assertEqual(verdict_problems(back), verdict_problems(data))

    def test_case7_empty_config_is_an_empty_object(self):
        self.assertEqual(uc.serialize_config({}), b"{}\n")

    def test_case7_non_ascii_values_are_refused(self):
        for data in ({"plans_dir": "ma" + chr(241) + "a"}, {"aliases": {nm.PLANNER: "ma" + chr(241) + "a"}}):
            with self.subTest(data=ascii(data)):
                with self.assertRaises(ValueError):
                    uc.serialize_config(data)

    def test_case7_invalid_data_is_refused_with_a_fixed_message(self):
        bad = [{"level": True}, {"level": float("nan")}, {"level": 1.0}, {"level": 9}, {"__type": 1},
               {"plans_dir": "docs/../x"}, {"plans_dir": "docs/a__type"}, {"plans_dir": float("nan")},
               {None: 1}, {"aliases": {None: "x"}}, {"aliases": {nm.PLANNER: "x__type"}},
               {"aliases": {nm.PLANNER: float("nan")}}, {"aliases": []}, {"aliases": {nm.PLANNER: "Bad"}}]
        for data in bad:
            with self.subTest(data=repr(data)):
                with self.assertRaises(ValueError) as ctx:
                    uc.serialize_config(data)
                self.assertEqual(str(ctx.exception), "configuracion no serializable")

    def test_case7_a_valid_config_never_contains_the_type_marker(self):
        for data in (self.FULL, {}, {"level": 1}, {"aliases": {nm.PLANNER: "x_type"}}, {"plans_dir": "docs/x-type"}):
            with self.subTest(data=repr(data)):
                self.assertNotIn(b"__type", uc.serialize_config(data))

    def test_case7_a_non_serializable_value_is_a_value_error(self):
        # allow_nan=False y TypeError/ValueError internos salen como el mensaje fijo, aun con validacion vacia.
        with mock.patch.object(uc, "validate_config", return_value=[]):
            with self.assertRaises(ValueError) as ctx:
                uc.serialize_config({"level": float("nan")})
        self.assertEqual(str(ctx.exception), "configuracion no serializable")

    def test_case7_unknown_key_or_non_object_is_refused_without_echo(self):
        for bad in ({"zzz-secreta": 1}, [], None):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(ValueError) as ctx:
                    uc.serialize_config(bad)
                self.assertNotIn("secreta", str(ctx.exception))

    def test_case7_the_installer_json_reads_it_back_with_strict_python_json(self):
        out = uc.serialize_config(self.FULL)
        self.assertEqual(json.loads(out.decode("utf-8")), {"level": 3, "aliases": {nm.PLANNER: "mapa",
                                                                                   nm.QA: "amigo"},
                                                           "plans_dir": "planes"})


class SerializationSafety(unittest.TestCase):
    """Low de T1: serialize_config no puede saltarse la validacion ni leer dos veces un objeto cambiante."""

    def test_t2_serialize_has_no_public_bypass_parameters(self):
        self.assertEqual(list(inspect.signature(uc.serialize_config).parameters), ["data"])
        with self.assertRaises(TypeError):
            uc.serialize_config({"aliases": {"zzz": "x"}}, [], [])

    def test_t2_roles_and_paths_always_come_from_the_manifest(self):
        with self.assertRaises(ValueError):
            uc.serialize_config({"aliases": {"zzz": "mapa"}})
        calls = []
        real = uc.read_manifest

        def spy(*args):
            calls.append(args)
            return real(*args)

        with mock.patch.object(uc, "read_manifest", spy):
            uc.serialize_config({"level": 3})
        self.assertEqual(len(calls), 1)

    def test_t2_a_dict_subclass_is_refused_at_the_root_and_in_aliases(self):
        class Lying(dict):
            def __getitem__(self, key):
                return "otro"

        for data in (Lying(level=3), {"aliases": Lying({nm.PLANNER: "mapa"})}):
            with self.subTest(data=type(data).__name__):
                with self.assertRaises(ValueError) as ctx:
                    uc.serialize_config(data)
                self.assertEqual(str(ctx.exception), "configuracion no serializable")

    def test_t2_the_output_comes_from_the_validated_snapshot(self):
        data = {"level": 3, "aliases": {nm.PLANNER: "mapa"}}
        real = uc.validate_config

        def mutating(snapshot, roles, paths):
            problems = real(snapshot, roles, paths)
            data["level"] = 9   # el original cambia tras validar: no debe llegar a la salida
            data["aliases"][nm.PLANNER] = "Bad Alias"
            return problems

        with mock.patch.object(uc, "validate_config", mutating):
            out = uc.serialize_config(data)
        self.assertEqual(json.loads(out), {"level": 3, "aliases": {nm.PLANNER: "mapa"}})

    def test_t2_the_plans_corpus_is_made_of_tuples(self):
        self.assertIsInstance(pr.PLANS_VALID, tuple)
        self.assertIsInstance(pr.PLANS_INVALID, tuple)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def make_junction(link, target):
    """Crea una junction de Windows; False si no se puede (otro sistema o sin permiso)."""
    if os.name != "nt":
        return False
    try:
        r = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and os.path.exists(link)


def make_symlink(link, target, is_dir=False):
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        return False
    return True


class TmpCase(unittest.TestCase):
    """Carpeta temporal por prueba: <root>/dest es el destino. Nada toca el ~/.claude real."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = os.path.realpath(self._tmp.name)
        self.target = os.path.join(self.root, "dest")
        os.mkdir(self.target)
        self.cfg = os.path.join(self.target, uc.CONFIG_NAME)

    def put(self, data, path=None):
        with open(self.cfg if path is None else path, "wb") as f:
            f.write(data)
        return data

    def content(self):
        with open(self.cfg, "rb") as f:
            return f.read()

    def listing(self):
        return sorted(os.listdir(self.target))

    def snapshot(self, folder=None):
        out = {}
        base = self.root if folder is None else folder
        for dirpath, dirnames, filenames in os.walk(base):
            for name in dirnames:
                out[os.path.relpath(os.path.join(dirpath, name), base)] = None
            for name in filenames:
                full = os.path.join(dirpath, name)
                with open(full, "rb") as f:
                    out[os.path.relpath(full, base)] = f.read()
        return out

    def assertFixed(self, exc):
        """Ni el contenido del archivo, ni rutas, ni la excepcion de origen salen en el error."""
        text = str(exc) + repr(exc) + repr(exc.args)
        for bad in (self.root, self._tmp.name, "SECRETO", "secreto"):
            self.assertNotIn(bad, text)
        self.assertIsNone(exc.__context__)
        self.assertIn(exc.reason, uc.ERROR_REASONS)
        self.assertEqual(str(exc), uc.ERROR_MESSAGES[exc.reason])


class ReadConfig(TmpCase):
    """Caso 8."""

    def read(self):
        return uc.read_config(self.target)

    def assertInvalid(self, data, reason):
        self.put(data)
        res = self.read()
        self.assertEqual((res.status, res.reason, res.data), ("invalido", reason, None), res)
        self.assertEqual(res.etag, sha(data))
        self.assertIn(res.reason, uc.READ_REASONS)
        return res

    def test_case8_absent(self):
        res = self.read()
        self.assertEqual((res.status, res.etag, res.reason), ("ausente", "ausente", None))
        self.assertEqual(res.data, {})
        self.assertEqual(self.listing(), [])

    def test_case8_valid_file_and_etag_is_the_sha256_of_the_bytes(self):
        data = self.put(uc.serialize_config({"level": 3, "aliases": {nm.PLANNER: "mapa"}, "plans_dir": "planes"}))
        res = self.read()
        self.assertEqual(res.status, "valido")
        self.assertEqual(res.data, {"level": 3, "aliases": {nm.PLANNER: "mapa"}, "plans_dir": "planes"})
        self.assertEqual(res.etag, sha(data))
        self.assertIsNone(res.reason)

    def test_case8_empty_object_and_defaults_are_valid(self):
        for raw in (b"{}", b"  {\n}\n", b'{"level": 5}', b'{"plans_dir": "docs/plans"}'):
            with self.subTest(raw=raw):
                self.put(raw)
                self.assertEqual(self.read().status, "valido")

    def test_case8_bom_is_accepted_and_counted_in_the_etag(self):
        raw = b"\xef\xbb\xbf" + b'{"level": 2}'
        self.put(raw)
        res = self.read()
        self.assertEqual((res.status, res.data, res.etag), ("valido", {"level": 2}, sha(raw)))

    def test_case8_the_size_cap_is_on_what_was_read(self):
        self.assertEqual(uc.CONFIG_MAX_BYTES, 65536)
        exact = b"{" + b" " * (uc.CONFIG_MAX_BYTES - 2) + b"}"
        self.assertEqual(len(exact), uc.CONFIG_MAX_BYTES)
        self.put(exact)
        self.assertEqual(self.read().status, "valido")
        big = b"{" + b" " * (uc.CONFIG_MAX_BYTES - 1) + b"}"
        self.put(big)
        res = self.read()
        self.assertEqual((res.status, res.reason), ("invalido", "too_large"))
        self.assertNotEqual(res.etag, "ausente")
        huge = b"{" + b" " * (uc.CONFIG_MAX_BYTES * 4) + b"}"
        self.put(huge)
        self.assertEqual(self.read().reason, "too_large")

    def test_case8_too_large_etag_covers_the_tail_via_size_and_mtime(self):
        head = b" " * (uc.CONFIG_MAX_BYTES + 1)
        self.put(head + b"A")
        os.utime(self.cfg, ns=(1_000_000_000_000_000_000, 1_000_000_000_000_000_000))
        e_a = self.read().etag
        self.put(head + b"B")
        os.utime(self.cfg, ns=(1_100_000_000_000_000_000, 1_100_000_000_000_000_000))
        e_b = self.read().etag
        self.assertNotEqual(e_a, e_b)
        self.put(head + b"BB")
        os.utime(self.cfg, ns=(1_100_000_000_000_000_000, 1_100_000_000_000_000_000))
        self.assertNotEqual(self.read().etag, e_b)

    def test_case8_write_does_not_clobber_a_too_large_file_changed_at_the_tail(self):
        head = b" " * (uc.CONFIG_MAX_BYTES + 1)
        self.put(head + b"A")
        os.utime(self.cfg, ns=(1_000_000_000_000_000_000, 1_000_000_000_000_000_000))
        etag = self.read().etag
        self.put(head + b"B")
        os.utime(self.cfg, ns=(1_100_000_000_000_000_000, 1_100_000_000_000_000_000))
        with self.assertRaises(uc.ConfigConflict):
            uc.write_config(self.target, {"level": 2}, etag, replace_invalid=True)
        self.assertEqual(self.content(), head + b"B")

    def test_case8_read_opens_with_nonblocking_when_the_system_has_it(self):
        self.put(b"{}")
        flags = []

        def spy(path, fl, *args, **kwargs):
            flags.append(fl)
            raise OSError("prueba")

        with mock.patch.object(os, "O_NONBLOCK", 0o4000, create=True), mock.patch.object(os, "open", spy):
            self.read()
        self.assertTrue(flags)
        self.assertTrue(flags[0] & 0o4000)

    def test_case8_a_bad_target_is_a_fixed_invalid_result(self):
        for bad in (None, "x\0y", "", 5, b"x"):
            with self.subTest(target=repr(bad)):
                res = uc.read_config(bad)
                self.assertEqual((res.status, res.data, res.reason), ("invalido", None, "unreadable"))
                self.assertEqual(res.etag, uc.ETAG_UNREADABLE)

    def test_case8_a_junction_or_symlink_target_is_invalid_link(self):
        real = os.path.join(self.root, "real")
        os.mkdir(real)
        self.put(b"{}", os.path.join(real, uc.CONFIG_NAME))
        link = os.path.join(self.root, "enlace")
        if not (make_junction(link, real) or make_symlink(link, real, True)):
            self.skipTest("no se pueden crear junctions ni enlaces")
        res = uc.read_config(link)
        self.assertEqual((res.status, res.reason, res.etag), ("invalido", "link", uc.ETAG_UNREADABLE))

    def test_case8_a_file_replaced_just_before_opening_is_unreadable(self):
        self.put(b'{"level": 1}')
        other = os.path.join(self.target, "otro.tmp")
        real = os.open
        done = []

        def swap(path, flags, *args, **kwargs):
            if not done and os.path.basename(path) == uc.CONFIG_NAME:
                done.append(True)
                self.put(b'{"level": 2}', other)
                os.replace(other, self.cfg)
            return real(path, flags, *args, **kwargs)

        with mock.patch.object(os, "open", swap):
            res = self.read()
        self.assertTrue(done)
        self.assertEqual((res.status, res.reason), ("invalido", "unreadable"))

    def test_case8_reads_at_most_the_cap_plus_one(self):
        self.put(b"{" + b" " * (uc.CONFIG_MAX_BYTES * 3) + b"}")
        asked = []
        real = os.read

        def spy(fd, n):
            asked.append(n)
            return real(fd, n)

        with mock.patch.object(os, "read", spy):
            self.assertEqual(self.read().reason, "too_large")
        self.assertLessEqual(sum(asked), uc.CONFIG_MAX_BYTES + 1)

    def test_case8_the_file_is_opened_once(self):
        self.put(b"{}")
        real = os.open
        paths = []

        def spy(path, *args, **kwargs):
            paths.append(path)
            return real(path, *args, **kwargs)

        with mock.patch.object(os, "open", spy):
            self.read()
        self.assertEqual(paths.count(self.cfg), 1)

    def test_case8_not_utf8(self):
        for raw in (b"\xff\xfe{}", b'{"plans_dir": "\xc0\xaf"}', b"\xed\xa0\x80", b'{"level": 3}\xff', b"\x80"):
            with self.subTest(raw=raw):
                self.assertInvalid(raw, "not_utf8")

    def test_case8_empty_or_blank(self):
        for raw in (b"", b"   \n\t", b"\xef\xbb\xbf", b"\xef\xbb\xbf  \n"):
            with self.subTest(raw=raw):
                self.assertInvalid(raw, "empty")

    def test_case8_broken_json(self):
        role = nm.PLANNER.encode()
        for raw in (b"{", b'{"level": }', b"{'level': 3}", b'{"level": +3}', b'{"level": 03}', b'{"level": 3,}',
                    b'{"level": 3} x', b"nope", b'{"level": NaN}', b'{"level": Infinity}', b'{"level": -Infinity}',
                    b'{"plans_dir": NaN}', b'{"aliases": {"' + role + b'": Infinity}}',
                    b"[" * 30000, b"{" + b'"a":{' * 12000):
            with self.subTest(raw=raw[:30]):
                self.assertInvalid(raw, "bad_json")

    def test_case8_root_must_be_an_object(self):
        for raw in (b"[]", b'"x"', b"3", b"null", b"true", b"[{}]"):
            with self.subTest(raw=raw):
                self.assertInvalid(raw, "not_object")

    def test_case8_repeated_keys_are_refused(self):
        role = nm.PLANNER.encode()
        for raw in (b'{"level": 3, "level": 4}', b'{"level": 3, "level": 3}',
                    b'{"plans_dir": "a", "aliases": {}, "plans_dir": "b"}',
                    b'{"aliases": {"' + role + b'": "a", "' + role + b'": "b"}}',
                    b'{"level": 3, "lev\\u0065l": 4}'):
            with self.subTest(raw=raw):
                self.assertInvalid(raw, "duplicate_key")

    def test_case8_type_marker_in_the_raw_text(self):
        role = nm.PLANNER.encode()
        for raw in (b'{"__type": 1}', b'{"plans_dir": "a__type"}', b'{"aliases": {"' + role + b'": "x__type"}}',
                    b'{"level": 3, "x": "__type"}'):
            with self.subTest(raw=raw):
                self.assertInvalid(raw, "type_marker")

    def test_case8_type_marker_hidden_behind_unicode_escapes(self):
        for raw in (b'{"\\u005f_type": 1}', b'{"_\\u005ftype": 1}', b'{"\\u005f\\u005ftype": 1}',
                    b'{"plans_dir": "a\\u005f\\u005ftype"}', b'{"plans_dir": "a_\\u005Ftype"}',
                    b'{"plans_dir": "a\\u005F\\u005F\\u0074ype"}'):
            with self.subTest(raw=raw):
                self.assertInvalid(raw, "type_marker")

    def test_case8_duplicate_key_plus_hidden_marker_is_invalid(self):
        # Python se queda con la ultima clave (valida); el instalador rechaza el archivo entero.
        for raw in (b'{"plans_dir":"a__type","plans_dir":"planes"}',
                    b'{"plans_dir":"a\\u005f\\u005ftype","plans_dir":"planes"}',
                    b'{"plans_dir":"planes","plans_dir":"a__type"}'):
            with self.subTest(raw=raw):
                self.put(raw)
                res = self.read()
                self.assertEqual(res.status, "invalido")
                self.assertIsNone(res.data)
        self.put(b'{"plans_dir":"a__type","plans_dir":"planes"}')
        self.assertEqual(self.read().reason, "type_marker")

    def test_case8_near_markers_are_valid(self):
        for raw in (b'{"plans_dir": "a_type"}', b'{"plans_dir": "x-type"}', b'{"plans_dir": "a_\\u0074ype"}'):
            with self.subTest(raw=raw):
                self.put(raw)
                self.assertEqual(self.read().status, "valido")

    def test_case8_unknown_keys_and_bad_values_are_invalid_config(self):
        for raw in (b'{"target": "x"}', b'{"Level": 3}', b'{"level": "3"}', b'{"level": 3.0}', b'{"level": true}',
                    b'{"plans_dir": "Docs"}', b'{"aliases": []}', b'{"aliases": {"zzz": "mapa"}}'):
            with self.subTest(raw=raw):
                self.put(raw)
                res = self.read()
                self.assertEqual((res.status, res.reason, res.data), ("invalido", "invalid_config", None))
                self.assertGreaterEqual(len(res.problems), 1)
                for field, reason in res.problems:
                    self.assertIn(reason, uc.ALL_REASONS)

    def test_case8_no_content_in_the_result(self):
        for raw in (b'{"level": "SECRETO-77", "clave-SECRETA": 1}', b'{"plans_dir": "SECRETO"',
                    b'{"aliases": {"SECRETO": "SECRETO"}}', b"\xffSECRETO", b'{"SECRETO": 1, "SECRETO": 2}'):
            with self.subTest(raw=raw):
                self.put(raw)
                res = self.read()
                text = repr(res) + str(tuple(res))
                self.assertEqual(res.status, "invalido")
                self.assertNotIn("SECRETO", text)
                self.assertNotIn(self.root, text)

    def test_case8_a_folder_with_the_name_is_refused(self):
        os.mkdir(self.cfg)
        res = self.read()
        self.assertEqual((res.status, res.reason), ("invalido", "not_file"))
        self.assertEqual(os.listdir(self.cfg), [])

    def test_case8_a_symlink_is_refused(self):
        other = os.path.join(self.root, "otro.json")
        self.put(b'{"level": 2}', other)
        if not make_symlink(self.cfg, other):
            self.skipTest("no se pueden crear enlaces simbolicos")
        res = self.read()
        self.assertEqual((res.status, res.reason), ("invalido", "link"))

    def test_case8_a_junction_is_refused(self):
        other = os.path.join(self.root, "carpeta")
        os.mkdir(other)
        if not make_junction(self.cfg, other):
            self.skipTest("no se pueden crear junctions (solo Windows)")
        res = self.read()
        self.assertEqual((res.status, res.reason), ("invalido", "link"))

    def test_case8_manifest_failure_is_a_fixed_error(self):
        self.put(b"{}")
        excs = (OSError("SECRETO " + self.root), ValueError("SECRETO"), TypeError("SECRETO"),
                UnicodeDecodeError("utf-8", b"", 0, 1, "SECRETO"), RecursionError("SECRETO"))
        for exc in excs:
            with self.subTest(exc=type(exc).__name__):
                with mock.patch.object(uc, "read_manifest", side_effect=exc):
                    with self.assertRaises(uc.ConfigError) as ctx:
                        self.read()
                self.assertEqual(ctx.exception.reason, "manifest")
                self.assertFixed(ctx.exception)

    def test_case8_manifest_failure_in_serialize_is_a_fixed_value_error(self):
        with mock.patch.object(uc, "read_manifest", side_effect=OSError("SECRETO")):
            with self.assertRaises(ValueError) as ctx:
                uc.serialize_config({})
        self.assertEqual(str(ctx.exception), "configuracion no serializable")
        self.assertIsNone(ctx.exception.__context__)

    def test_case8_read_never_writes_or_leaves_temporaries(self):
        self.put(b'{"level": 4}')
        before = self.snapshot()
        self.read()
        self.assertEqual(self.snapshot(), before)


class WriteConfig(TmpCase):
    """Caso 9."""

    DATA = {"level": 3, "aliases": {nm.PLANNER: "mapa"}, "plans_dir": "planes"}

    def test_case9_exact_bytes_and_new_etag_from_absent(self):
        etag = uc.write_config(self.target, self.DATA, "ausente")
        want = uc.serialize_config(self.DATA)
        self.assertEqual(self.content(), want)
        self.assertEqual(etag, sha(want))
        self.assertEqual(self.listing(), [uc.CONFIG_NAME])
        res = uc.read_config(self.target)
        self.assertEqual((res.status, res.etag), ("valido", etag))

    def test_case9_overwrite_with_the_current_etag(self):
        old = self.put(b'{"level": 1}')
        etag = uc.write_config(self.target, {"level": 2}, sha(old))
        self.assertEqual(self.content(), b'{\n  "level": 2\n}\n')
        self.assertEqual(etag, sha(self.content()))
        self.assertEqual(self.listing(), [uc.CONFIG_NAME])

    def test_case9_the_returned_etag_chains_into_the_next_write(self):
        e1 = uc.write_config(self.target, {"level": 1}, "ausente")
        e2 = uc.write_config(self.target, {"level": 2}, e1)
        e3 = uc.write_config(self.target, {}, e2)
        self.assertEqual(self.content(), b"{}\n")
        self.assertEqual(len({e1, e2, e3}), 3)

    def test_case9_only_the_temporary_is_opened_for_writing_and_nothing_is_deleted_on_success(self):
        write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
        opened, removed = [], []
        real_open, real_unlink, real_remove = os.open, os.unlink, os.remove

        def spy_open(path, flags, *args, **kwargs):
            if flags & write_flags:
                opened.append(path)
            return real_open(path, flags, *args, **kwargs)

        def spy_unlink(path, *args, **kwargs):
            removed.append(path)
            return real_unlink(path, *args, **kwargs)

        def spy_remove(path, *args, **kwargs):
            removed.append(path)
            return real_remove(path, *args, **kwargs)

        self.put(b"{}")
        with mock.patch.object(os, "open", spy_open), mock.patch.object(os, "unlink", spy_unlink), \
                mock.patch.object(os, "remove", spy_remove):
            uc.write_config(self.target, self.DATA, sha(b"{}"))
        self.assertEqual(len(opened), 1)
        self.assertEqual(os.path.dirname(opened[0]), self.target)
        self.assertNotEqual(os.path.basename(opened[0]), uc.CONFIG_NAME)
        self.assertTrue(os.path.basename(opened[0]).endswith(".tmp"))
        self.assertEqual(removed, [])

    def test_case9_the_temporary_is_exclusive_and_a_preexisting_one_is_left_alone(self):
        fixed = bytes(range(8))
        tmp = os.path.join(self.target, "." + uc.CONFIG_NAME + "." + fixed.hex() + ".tmp")
        with open(tmp, "wb") as f:
            f.write(b"AJENO")
        old = self.put(b"{}")
        with mock.patch.object(os, "urandom", return_value=fixed):
            with self.assertRaises(uc.ConfigError) as ctx:
                uc.write_config(self.target, self.DATA, sha(old))
        self.assertEqual(ctx.exception.reason, "tmp_create")
        self.assertFixed(ctx.exception)
        with open(tmp, "rb") as f:
            self.assertEqual(f.read(), b"AJENO")
        self.assertEqual(self.content(), old)

    def test_case9_a_failure_before_replace_leaves_the_file_and_no_temporary(self):
        old = self.put(b'{"level": 4}')
        before = self.snapshot()
        failures = [("os.replace", OSError("SECRETO " + self.root), "replace"),
                    ("os.write", OSError("SECRETO"), "write"),
                    ("os.replace", PermissionError("SECRETO"), "replace")]
        for name, exc, reason in failures:
            with self.subTest(patch=name, exc=type(exc).__name__):
                with mock.patch(name, side_effect=exc):
                    with self.assertRaises(uc.ConfigError) as ctx:
                        uc.write_config(self.target, self.DATA, sha(old))
                self.assertEqual(ctx.exception.reason, reason)
                self.assertFixed(ctx.exception)
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(self.listing(), [uc.CONFIG_NAME])

    def test_case9_a_keyboard_interrupt_still_removes_the_temporary(self):
        old = self.put(b'{"level": 4}')
        with mock.patch("os.replace", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                uc.write_config(self.target, self.DATA, sha(old))
        self.assertEqual(self.listing(), [uc.CONFIG_NAME])
        self.assertEqual(self.content(), old)

    def test_case9_a_failure_from_absent_leaves_the_folder_empty(self):
        with mock.patch("os.replace", side_effect=OSError("SECRETO")):
            with self.assertRaises(uc.ConfigError):
                uc.write_config(self.target, self.DATA, "ausente")
        self.assertEqual(self.listing(), [])

    def test_case9_unserializable_data_writes_nothing(self):
        old = self.put(b"{}")
        for data in ({"level": 9}, {"zzz": 1}, [], None, {"aliases": {nm.PLANNER: "Bad"}}, {"plans_dir": "a__type"}):
            with self.subTest(data=repr(data)):
                with self.assertRaises(uc.ConfigError) as ctx:
                    uc.write_config(self.target, data, sha(old))
                self.assertEqual(ctx.exception.reason, "serialize")
                self.assertFixed(ctx.exception)
        self.assertEqual(self.listing(), [uc.CONFIG_NAME])
        self.assertEqual(self.content(), old)

    def test_case9_the_manifest_failing_writes_nothing(self):
        with mock.patch.object(uc, "read_manifest", side_effect=OSError("SECRETO")):
            with self.assertRaises(uc.ConfigError) as ctx:
                uc.write_config(self.target, self.DATA, "ausente")
        self.assertFixed(ctx.exception)
        self.assertEqual(ctx.exception.reason, "manifest")
        self.assertEqual(self.listing(), [])

    def test_case9_a_bad_target_is_a_fixed_error(self):
        for bad in (None, "x\0y", "", 5):
            with self.subTest(target=repr(bad)):
                with self.assertRaises(uc.ConfigError) as ctx:
                    uc.write_config(bad, self.DATA, "ausente")
                self.assertFixed(ctx.exception)

    def test_case9_a_folder_swapped_before_replace_is_changed(self):
        old = self.put(b'{"level": 1}')
        real = uc._fill_temporary
        moved = os.path.join(self.root, "movida")

        def racing(fd, data):
            ok = real(fd, data)
            os.rename(self.target, moved)
            os.mkdir(self.target)
            return ok

        with mock.patch.object(uc, "_fill_temporary", racing):
            with self.assertRaises(uc.ConfigError) as ctx:
                uc.write_config(self.target, self.DATA, sha(old))
        self.assertEqual(ctx.exception.reason, "changed")
        self.assertFixed(ctx.exception)
        self.assertEqual(os.listdir(self.target), [])
        # Decision explicita (limite aceptado, docstring de write_config): el temporal se borra por ruta y la ruta
        # ya apunta a la carpeta nueva, asi que en la carpeta movida queda abandonado (sin dir_fd en Windows no se
        # puede cerrar). El archivo de configuracion de la carpeta movida sigue intacto.
        left = sorted(os.listdir(moved))
        self.assertEqual(len(left), 2, left)
        self.assertIn(uc.CONFIG_NAME, left)
        self.assertEqual(len([n for n in left if n.endswith(".tmp")]), 1)
        with open(os.path.join(moved, uc.CONFIG_NAME), "rb") as f:
            self.assertEqual(f.read(), old)

    def test_case9_a_missing_folder_is_a_fixed_error(self):
        with self.assertRaises(uc.ConfigError) as ctx:
            uc.write_config(os.path.join(self.root, "no-existe"), self.DATA, "ausente")
        self.assertFixed(ctx.exception)
        self.assertEqual(self.listing(), [])

    @unittest.skipIf(os.name == "nt", "los permisos 0600 son de POSIX")
    def test_case9_the_temporary_is_created_with_mode_0600(self):
        modes = []
        real = os.replace

        def spy(src, dst):
            modes.append(os.stat(src).st_mode & 0o777)
            return real(src, dst)

        with mock.patch("os.replace", spy):
            uc.write_config(self.target, self.DATA, "ausente")
        self.assertEqual(modes, [0o600])


class WriteLinks(TmpCase):
    """Caso 10."""

    DATA = {"level": 2}

    def assertRefused(self, reason=None):
        with self.assertRaises(uc.ConfigError) as ctx:
            uc.write_config(self.target, self.DATA, uc.read_config(self.target).etag)
        self.assertNotIsInstance(ctx.exception, uc.ConfigConflict)
        self.assertFixed(ctx.exception)
        if reason is not None:
            self.assertEqual(ctx.exception.reason, reason)
        self.assertEqual([n for n in os.listdir(self.target) if n.endswith(".tmp")], [])

    def test_case10_destination_symlink(self):
        other = os.path.join(self.root, "otro.json")
        self.put(b'{"level": 1}', other)
        if not make_symlink(self.cfg, other):
            self.skipTest("no se pueden crear enlaces simbolicos")
        self.assertRefused("link")
        with open(other, "rb") as f:
            self.assertEqual(f.read(), b'{"level": 1}')

    def test_case10_destination_dangling_symlink(self):
        if not make_symlink(self.cfg, os.path.join(self.root, "no-existe.json")):
            self.skipTest("no se pueden crear enlaces simbolicos")
        self.assertRefused("link")
        self.assertFalse(os.path.exists(os.path.join(self.root, "no-existe.json")))

    def test_case10_destination_junction(self):
        other = os.path.join(self.root, "carpeta")
        os.mkdir(other)
        if not make_junction(self.cfg, other):
            self.skipTest("no se pueden crear junctions (solo Windows)")
        self.assertRefused("link")
        self.assertEqual(os.listdir(other), [])

    def test_case10_destination_with_two_hard_links(self):
        self.put(b'{"level": 1}')
        twin = os.path.join(self.root, "gemelo.json")
        try:
            os.link(self.cfg, twin)
        except OSError:
            self.skipTest("no se pueden crear enlaces duros")
        with self.assertRaises(uc.ConfigError) as ctx:
            uc.write_config(self.target, self.DATA, sha(b'{"level": 1}'))
        self.assertEqual(ctx.exception.reason, "hardlink")
        self.assertFixed(ctx.exception)
        with open(twin, "rb") as f:
            self.assertEqual(f.read(), b'{"level": 1}')
        self.assertEqual(self.content(), b'{"level": 1}')
        self.assertEqual(self.listing(), [uc.CONFIG_NAME])

    def test_case10_destination_is_a_folder(self):
        os.mkdir(self.cfg)
        self.assertRefused("not_file")
        self.assertTrue(os.path.isdir(self.cfg))

    def test_case10_folder_is_a_symlink(self):
        real = os.path.join(self.root, "real")
        os.mkdir(real)
        link = os.path.join(self.root, "enlace")
        if not make_symlink(link, real, True):
            self.skipTest("no se pueden crear enlaces simbolicos")
        with self.assertRaises(uc.ConfigError) as ctx:
            uc.write_config(link, self.DATA, "ausente")
        self.assertFixed(ctx.exception)
        self.assertEqual(os.listdir(real), [])

    def test_case10_folder_is_a_junction(self):
        real = os.path.join(self.root, "real")
        os.mkdir(real)
        link = os.path.join(self.root, "union")
        if not make_junction(link, real):
            self.skipTest("no se pueden crear junctions (solo Windows)")
        with self.assertRaises(uc.ConfigError) as ctx:
            uc.write_config(link, self.DATA, "ausente")
        self.assertFixed(ctx.exception)
        self.assertEqual(os.listdir(real), [])

    def test_case10_a_hard_link_made_after_the_checks_is_caught_before_replace(self):
        old = self.put(b'{"level": 1}')
        twin = os.path.join(self.root, "gemelo.json")
        real = os.fsync
        made = []

        def racing(fd):
            try:
                os.link(self.cfg, twin)
                made.append(True)
            except OSError:
                pass
            return real(fd)

        with mock.patch("os.fsync", racing):
            try:
                uc.write_config(self.target, self.DATA, sha(old))
                raised = None
            except uc.ConfigError as exc:
                raised = exc
        if not made:
            self.skipTest("no se pueden crear enlaces duros")
        self.assertIsNotNone(raised)
        self.assertFixed(raised)
        self.assertEqual(self.content(), old)
        self.assertEqual(self.listing(), [uc.CONFIG_NAME])

    def test_case10_a_swap_to_a_folder_after_the_checks_is_caught_before_replace(self):
        old = self.put(b'{"level": 1}')
        real = os.fsync

        def racing(fd):
            os.remove(self.cfg)
            os.mkdir(self.cfg)
            return real(fd)

        with mock.patch("os.fsync", racing):
            with self.assertRaises(uc.ConfigError) as ctx:
                uc.write_config(self.target, self.DATA, sha(old))
        self.assertFixed(ctx.exception)
        self.assertTrue(os.path.isdir(self.cfg))
        self.assertEqual([n for n in self.listing() if n.endswith(".tmp")], [])


class WriteConflict(TmpCase):
    """Caso 11."""

    DATA = {"level": 2}

    def test_case11_a_stale_etag_is_a_conflict_and_the_file_is_intact(self):
        old = self.put(b'{"level": 1}')
        stale = sha(old)
        edited = self.put(b'{"level": 4}')
        with self.assertRaises(uc.ConfigConflict) as ctx:
            uc.write_config(self.target, self.DATA, stale)
        self.assertEqual(ctx.exception.reason, "conflict")
        self.assertFixed(ctx.exception)
        self.assertIsInstance(ctx.exception, uc.ConfigError)
        self.assertEqual(self.content(), edited)
        self.assertEqual(self.listing(), [uc.CONFIG_NAME])

    def test_case11_absent_etag_but_the_file_appeared(self):
        edited = self.put(b'{"level": 4}')
        with self.assertRaises(uc.ConfigConflict):
            uc.write_config(self.target, self.DATA, "ausente")
        self.assertEqual(self.content(), edited)

    def test_case11_a_real_etag_but_the_file_was_deleted(self):
        with self.assertRaises(uc.ConfigConflict):
            uc.write_config(self.target, self.DATA, sha(b"{}"))
        self.assertEqual(self.listing(), [])

    def test_case11_garbage_etags_conflict(self):
        old = self.put(b"{}")
        for etag in ("", "x", None, 5, sha(old).upper(), sha(old)[:-1], sha(old) + "0"):
            with self.subTest(etag=repr(etag)):
                with self.assertRaises(uc.ConfigConflict):
                    uc.write_config(self.target, self.DATA, etag)
        self.assertEqual(self.content(), old)

    def test_case11_a_manual_edit_between_the_checks_and_replace_is_not_overwritten(self):
        old = self.put(b'{"level": 1}')
        real = os.fsync

        def racing(fd):
            self.put(b'{"level": 4}')
            return real(fd)

        with mock.patch("os.fsync", racing):
            with self.assertRaises(uc.ConfigConflict) as ctx:
                uc.write_config(self.target, self.DATA, sha(old))
        self.assertFixed(ctx.exception)
        self.assertEqual(self.content(), b'{"level": 4}')
        self.assertEqual(self.listing(), [uc.CONFIG_NAME])

    def test_case11_an_invalid_file_needs_replace_invalid(self):
        for raw in (b"{", b'{"level": 9}', b"\xff", b'{"level": 1, "level": 2}', b'{"__type": 1}', b"[]", b""):
            with self.subTest(raw=raw):
                old = self.put(raw)
                with self.assertRaises(uc.ConfigError) as ctx:
                    uc.write_config(self.target, self.DATA, sha(old))
                self.assertNotIsInstance(ctx.exception, uc.ConfigConflict)
                self.assertEqual(ctx.exception.reason, "invalid_file")
                self.assertFixed(ctx.exception)
                self.assertEqual(self.content(), old)
                self.assertEqual(self.listing(), [uc.CONFIG_NAME])

    def test_case11_replace_invalid_overwrites_an_invalid_file(self):
        old = self.put(b"{")
        etag = uc.write_config(self.target, self.DATA, sha(old), replace_invalid=True)
        self.assertEqual(self.content(), uc.serialize_config(self.DATA))
        self.assertEqual(etag, sha(self.content()))

    def test_case11_replace_invalid_still_checks_the_etag(self):
        old = self.put(b"{")
        stale = sha(old)
        self.put(b"{{")
        with self.assertRaises(uc.ConfigConflict):
            uc.write_config(self.target, self.DATA, stale, replace_invalid=True)
        self.assertEqual(self.content(), b"{{")

    def test_case11_replace_invalid_on_a_valid_file_just_writes(self):
        old = self.put(b'{"level": 1}')
        uc.write_config(self.target, self.DATA, sha(old), replace_invalid=True)
        self.assertEqual(self.content(), uc.serialize_config(self.DATA))

    def test_case11_replace_invalid_must_be_exactly_true(self):
        old = self.put(b"{")
        for flag in (1, "true", [1], None, 0):
            with self.subTest(flag=repr(flag)):
                with self.assertRaises(uc.ConfigError):
                    uc.write_config(self.target, self.DATA, sha(old), replace_invalid=flag)
                self.assertEqual(self.content(), old)

    def test_case11_a_too_large_invalid_file_is_replaced_only_on_request(self):
        old = self.put(b"{" + b" " * (uc.CONFIG_MAX_BYTES * 2) + b"}")
        res = uc.read_config(self.target)
        with self.assertRaises(uc.ConfigError) as ctx:
            uc.write_config(self.target, self.DATA, res.etag)
        self.assertEqual(ctx.exception.reason, "invalid_file")
        uc.write_config(self.target, self.DATA, res.etag, replace_invalid=True)
        self.assertEqual(self.content(), uc.serialize_config(self.DATA))
        self.assertNotEqual(old, self.content())

    def test_case11_the_module_never_deletes_the_configuration(self):
        removed = []
        real = {"unlink": os.unlink, "remove": os.remove, "rmdir": os.rmdir}

        def spy(kind):
            def inner(path, *args, **kwargs):
                removed.append(os.path.basename(path))
                return real[kind](path, *args, **kwargs)
            return inner

        old = self.put(b"{")
        with mock.patch.object(os, "unlink", spy("unlink")), mock.patch.object(os, "remove", spy("remove")), \
                mock.patch.object(os, "rmdir", spy("rmdir")):
            for call in (lambda: uc.write_config(self.target, self.DATA, sha(old)),
                         lambda: uc.write_config(self.target, {"level": 9}, sha(old), replace_invalid=True),
                         lambda: uc.write_config(self.target, self.DATA, "x")):
                with self.assertRaises(uc.ConfigError):
                    call()
            with mock.patch("os.replace", side_effect=OSError):
                with self.assertRaises(uc.ConfigError):
                    uc.write_config(self.target, self.DATA, sha(old), replace_invalid=True)
        self.assertNotIn(uc.CONFIG_NAME, removed)
        self.assertEqual(len(removed), 1)
        for name in removed:
            self.assertTrue(name.startswith(".") and name.endswith(".tmp"), name)
        self.assertEqual(self.content(), old)

    def test_case11_the_module_has_no_other_delete_calls(self):
        with open(os.path.join(ROOT, "tools", "ui_config.py"), "rb") as f:
            text = f.read().decode("ascii")
        self.assertNotIn("shutil", text)
        self.assertNotIn("os.rmdir", text)
        self.assertNotIn("os.removedirs", text)
        self.assertEqual(len(re.findall(r"os\.(?:unlink|remove)\(", text)), 1)


class Hardening(TmpCase):
    """Revision de T2: guarda estructural, cierres que fallan, carpeta de lectura, rutas absolutas, enlace."""

    DATA = {"level": 2}

    def test_unreadable_file_is_refused_even_with_replace_invalid(self):
        old = self.put(b'{"level": 1}')
        before = self.snapshot()
        real = os.open

        def deny(path, flags, *args, **kwargs):
            if os.path.basename(path) == uc.CONFIG_NAME and not flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
                raise PermissionError("SECRETO")
            return real(path, flags, *args, **kwargs)

        for replace in (True, False):
            with self.subTest(replace_invalid=replace):
                with mock.patch.object(os, "open", deny):
                    self.assertEqual(uc.read_config(self.target).reason, "unreadable")
                    with self.assertRaises(uc.ConfigError) as ctx:
                        uc.write_config(self.target, self.DATA, uc.ETAG_UNREADABLE, replace_invalid=replace)
                self.assertEqual(ctx.exception.reason, "unreadable")
                self.assertFixed(ctx.exception)
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(self.content(), old)
                self.assertEqual([n for n in self.listing() if n.endswith(".tmp")], [])

    def test_a_failing_close_never_escapes_as_a_raw_oserror(self):
        real_close = os.close

        def failing(fd):
            real_close(fd)
            raise OSError(5, "EIO")

        self.put(b'{"level": 1}')
        with mock.patch.object(os, "close", failing):
            res = uc.read_config(self.target)
            state = uc._read_file(self.cfg)
        self.assertEqual((res.status, res.reason, res.etag), ("invalido", "unreadable", uc.ETAG_UNREADABLE))
        self.assertEqual(state, ("unreadable", None, None))
        tmp = os.path.join(self.target, "relleno.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
        with mock.patch.object(os, "close", failing):
            self.assertIs(uc._fill_temporary(fd, b"abc"), False)

    def test_a_failing_close_in_write_config_is_a_config_error_and_leaves_no_temporary(self):
        old = self.put(b'{"level": 1}')
        real_close = os.close
        mine = []

        def failing(fd):
            real_close(fd)
            if mine:
                raise OSError(5, "EIO")

        real_open = os.open

        def spy(path, flags, *args, **kwargs):
            fd = real_open(path, flags, *args, **kwargs)
            if flags & os.O_WRONLY:
                mine.append(fd)
            return fd

        with mock.patch.object(os, "open", spy), mock.patch.object(os, "close", failing):
            with self.assertRaises(uc.ConfigError) as ctx:
                uc.write_config(self.target, self.DATA, sha(old))
        self.assertEqual(ctx.exception.reason, "write")
        self.assertFixed(ctx.exception)
        self.assertEqual(self.listing(), [uc.CONFIG_NAME])
        self.assertEqual(self.content(), old)

    def test_read_of_a_missing_folder_or_a_file_is_invalid_unreadable(self):
        plain = os.path.join(self.root, "archivo")
        self.put(b"{}", plain)
        for bad in (os.path.join(self.root, "no-existe"), plain):
            with self.subTest(target=os.path.basename(bad)):
                res = uc.read_config(bad)
                self.assertEqual((res.status, res.data, res.reason, res.etag),
                                 ("invalido", None, "unreadable", uc.ETAG_UNREADABLE))
        self.assertEqual(os.listdir(self.root).count("no-existe"), 0)

    def test_a_target_that_is_not_absolute_is_refused_by_read_and_write(self):
        self.put(b"{}")
        before = self.snapshot()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)
        bad = ["rel/dir", ".", "dest", os.path.join("dest", "..", "dest")]
        drive = os.path.splitdrive(self.root)[0]
        if drive:
            bad.append(drive)   # "C:": la unidad sin ruta resuelve contra el directorio actual de esa unidad
        for target in bad:
            with self.subTest(target=target):
                res = uc.read_config(target)
                self.assertEqual((res.status, res.reason, res.etag), ("invalido", "unreadable", uc.ETAG_UNREADABLE))
                with self.assertRaises(uc.ConfigError) as ctx:
                    uc.write_config(target, self.DATA, "ausente")
                self.assertEqual(ctx.exception.reason, "target")
                self.assertFixed(ctx.exception)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(os.listdir(self.root), ["dest"])

    def test_folder_state_refuses_a_link_before_anything_else_is_read(self):
        before = self.snapshot()
        only_folders = lambda st: stat.S_ISDIR(st.st_mode)   # noqa: E731
        with mock.patch.object(uc, "_is_link", only_folders),                 mock.patch.object(uc, "read_config", side_effect=AssertionError("se leyo la configuracion")):
            with self.assertRaises(uc.ConfigError) as ctx:
                uc.write_config(self.target, self.DATA, "ausente")
            self.assertEqual(ctx.exception.reason, "link")
            self.assertFixed(ctx.exception)
            with self.assertRaises(uc.ConfigError) as direct:
                uc._folder_state(self.target)
            self.assertEqual(direct.exception.reason, "link")
        self.assertEqual(self.snapshot(), before)


class TargetPolicy(TmpCase):
    """Caso 12."""

    def setUp(self):
        super().setUp()
        self.home = os.path.join(self.root, "home")
        os.mkdir(self.home)
        self.user_dir = os.path.join(self.home, ".claude")
        os.mkdir(self.user_dir)
        env = mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home})
        env.start()
        self.addCleanup(env.stop)

    def refuse(self, path, reason, **kwargs):
        with self.assertRaises(uc.TargetError) as ctx:
            uc.check_target(path, **kwargs)
        self.assertEqual(ctx.exception.reason, reason)
        self.assertIn(reason, uc.TARGET_REASONS)
        text = str(ctx.exception) + repr(ctx.exception)
        self.assertNotIn(self.root, text)
        self.assertIsNone(ctx.exception.__context__)
        self.assertEqual(str(ctx.exception), uc.TARGET_MESSAGES[reason])

    def test_case12_a_normal_folder_returns_its_absolute_path(self):
        got = uc.check_target(self.target)
        self.assertTrue(os.path.isabs(got))
        self.assertTrue(os.path.samefile(got, self.target))

    def test_case12_a_relative_path_is_made_absolute(self):
        old = os.getcwd()
        os.chdir(self.root)
        try:
            got = uc.check_target("dest")
        finally:
            os.chdir(old)
        self.assertTrue(os.path.isabs(got))
        self.assertTrue(os.path.samefile(got, self.target))

    def test_case12_missing(self):
        self.refuse(os.path.join(self.root, "no-existe"), "missing")

    def test_case12_a_file_is_not_a_folder(self):
        path = os.path.join(self.root, "archivo")
        self.put(b"x", path)
        self.refuse(path, "not_dir")

    def test_case12_bad_values(self):
        for value in ("", None, 5, b"x", ["a"], "a\0b"):
            with self.subTest(value=repr(value)):
                with self.assertRaises(uc.TargetError) as ctx:
                    uc.check_target(value)
                self.assertEqual(ctx.exception.reason, "not_text")
                self.assertIsNone(ctx.exception.__context__)

    def test_case12_drive_root(self):
        self.refuse(os.path.splitdrive(self.root)[0] + os.sep, "root")
        self.refuse(os.sep, "root")

    def test_case12_a_symlink_is_refused(self):
        link = os.path.join(self.root, "enlace")
        if not make_symlink(link, self.target, True):
            self.skipTest("no se pueden crear enlaces simbolicos")
        self.refuse(link, "link")

    def test_case12_a_junction_is_refused(self):
        link = os.path.join(self.root, "union")
        if not make_junction(link, self.target):
            self.skipTest("no se pueden crear junctions (solo Windows)")
        self.refuse(link, "link")

    def test_case12_the_user_folder_needs_permission(self):
        self.refuse(self.user_dir, "user_dir")
        self.assertTrue(os.path.samefile(uc.check_target(self.user_dir, allow_user_dir=True), self.user_dir))

    def test_case12_other_spellings_of_the_user_folder(self):
        spellings = [os.path.join(self.home, "x", "..", ".claude"), self.user_dir + os.sep,
                     os.path.join(self.home, ".", ".claude")]
        for path in spellings:
            with self.subTest(path=path[len(self.root):]):
                self.refuse(path, "user_dir")
                self.assertTrue(os.path.samefile(uc.check_target(path, allow_user_dir=True), self.user_dir))

    @unittest.skipUnless(os.name == "nt", "mayusculas equivalentes solo en Windows")
    def test_case12_user_folder_with_other_case_on_windows(self):
        self.refuse(os.path.join(self.home, ".CLAUDE"), "user_dir")

    def test_case12_a_symlink_to_the_user_folder_is_refused_even_with_permission(self):
        link = os.path.join(self.root, "enlace")
        if not make_symlink(link, self.user_dir, True):
            self.skipTest("no se pueden crear enlaces simbolicos")
        self.refuse(link, "link")
        self.refuse(link, "link", allow_user_dir=True)

    def test_case12_a_subfolder_of_the_user_folder_is_not_the_user_folder(self):
        sub = os.path.join(self.user_dir, "agents")
        os.mkdir(sub)
        self.assertTrue(os.path.samefile(uc.check_target(sub), sub))

    def test_case12_when_the_user_folder_does_not_exist_other_targets_pass(self):
        os.rmdir(self.user_dir)
        self.assertTrue(os.path.samefile(uc.check_target(self.target), self.target))

    def test_case12_allow_user_dir_must_be_exactly_true(self):
        for flag in (1, "yes", [1]):
            with self.subTest(flag=repr(flag)):
                with self.assertRaises(uc.TargetError):
                    uc.check_target(self.user_dir, allow_user_dir=flag)

    def test_case12_the_check_never_writes(self):
        before = self.snapshot()
        uc.check_target(self.target)
        self.assertEqual(self.snapshot(), before)


class NothingOutside(TmpCase):
    """Caso 13."""

    def test_case13_only_the_configuration_changes_in_the_parent(self):
        self.put(b"AJENO", os.path.join(self.root, "hermano.txt"))
        os.mkdir(os.path.join(self.root, "vecina"))
        self.put(b"X", os.path.join(self.root, "vecina", "x.txt"))
        self.put(b"Y", os.path.join(self.target, "otro.txt"))
        before = self.snapshot()
        etag = uc.write_config(self.target, {"level": 3, "plans_dir": "planes"}, "ausente")
        after = self.snapshot()
        changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
        self.assertEqual(changed, {os.path.join("dest", uc.CONFIG_NAME)})
        uc.write_config(self.target, {"level": 4}, etag)
        after2 = self.snapshot()
        changed = {k for k in set(after) | set(after2) if after.get(k) != after2.get(k)}
        self.assertEqual(changed, {os.path.join("dest", uc.CONFIG_NAME)})

    def test_case13_failures_change_nothing_at_all(self):
        self.put(b"AJENO", os.path.join(self.root, "hermano.txt"))
        old = self.put(b"{")
        before = self.snapshot()
        cases = [lambda: uc.write_config(self.target, {"level": 3}, sha(old)),
                 lambda: uc.write_config(self.target, {"level": 3}, "x"),
                 lambda: uc.write_config(self.target, {"level": 33}, sha(old), replace_invalid=True)]
        for call in cases:
            with self.assertRaises(uc.ConfigError):
                call()
            self.assertEqual(self.snapshot(), before)

    def test_case13_the_destination_name_is_fixed(self):
        self.assertEqual(uc.CONFIG_NAME, "synclayer-config.json")
        uc.write_config(self.target, {}, "ausente")
        self.assertEqual(self.listing(), ["synclayer-config.json"])


class ReadBoundedFile(TmpCase):
    """Fase 8 T6: alias publico del lector endurecido, para tools/sl_cli.py."""

    def test_public_alias_is_the_hardened_reader(self):
        self.assertIs(uc.read_bounded_file, uc._read_file)

    def test_reads_a_regular_file_with_the_cap_plus_one(self):
        self.put(b"x" * (uc.CONFIG_MAX_BYTES + 10))
        status, raw, _stamp = uc.read_bounded_file(self.cfg)
        self.assertIsNone(status)
        self.assertEqual(len(raw), uc.CONFIG_MAX_BYTES + 1)

    def test_absent_and_not_file(self):
        self.assertEqual(uc.read_bounded_file(self.cfg)[0], "ausente")
        self.assertEqual(uc.read_bounded_file(self.target)[0], "not_file")


class LinkAndIdentityAliases(TmpCase):
    """Fase 13A T2: alias publicos de los ayudantes de enlace e identidad, para tools/sl_product.py."""

    def test_public_aliases_are_the_existing_helpers(self):
        self.assertIs(uc.is_link, uc._is_link)
        self.assertIs(uc.same_identity, uc._same_identity)

    def test_is_link_tells_a_folder_from_a_reparse_point(self):
        self.assertFalse(uc.is_link(os.lstat(self.target)))
        link = os.path.join(self.root, "enlace")
        try:
            os.symlink(self.target, link, target_is_directory=True)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("no se pueden crear enlaces simbolicos sin privilegio")
        self.assertTrue(uc.is_link(os.lstat(link)))

    def test_is_link_is_true_for_a_junction(self):
        link = os.path.join(self.root, "junction")
        try:
            import _winapi
            _winapi.CreateJunction(self.target, link)   # sin privilegio
        except (ImportError, AttributeError, OSError):
            self.skipTest("no se pueden crear junctions")
        self.assertTrue(uc.is_link(os.lstat(link)))
        self.assertFalse(uc.is_link(os.lstat(self.target)))

    def test_strict_same_file_is_the_existing_helper_and_fails_closed_without_identity(self):
        self.assertIs(uc.strict_same_file, uc._strict_same_file)
        st = os.lstat(self.root)
        fake = mock.Mock(st_ino=0, st_dev=st.st_dev, st_nlink=1)
        self.assertFalse(uc.strict_same_file(fake, fake))
        real = mock.Mock(st_ino=7, st_dev=1, st_nlink=1)
        self.assertTrue(uc.strict_same_file(real, real))
        self.assertFalse(uc.strict_same_file(real, mock.Mock(st_ino=7, st_dev=1, st_nlink=2)))

    def test_same_identity_compares_inode_and_device(self):
        a = os.lstat(self.target)
        b = os.lstat(self.root)
        self.assertTrue(uc.same_identity(a, os.lstat(self.target)))
        self.assertFalse(uc.same_identity(a, b))


if __name__ == "__main__":
    unittest.main()
