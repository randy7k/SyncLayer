"""Pruebas de la configuracion de la UI local (Fase 7, T1): casos 1 a 7 del plan
docs/plans/2026-11-30-fase7-ui-local.md. Constantes atadas a install.ps1, `level`, `aliases` y `plans_dir`
frente a las referencias independientes (aliases_ref, plans_ref), sin eco del valor, forma y serializacion.
Sin PowerShell: solo biblioteca estandar.
"""

import json
import os
import re
import sys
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
        corpus = pr.PLANS_VALID + pr.PLANS_INVALID + [None, 1, [], {}, True, 2.5]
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


if __name__ == "__main__":
    unittest.main()
