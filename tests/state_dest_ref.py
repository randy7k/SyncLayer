"""Corpus compartido de estados de proyecto (Fase 12, tarea B): lo evaluan Read-State de install.ps1 (modo proyecto, D43) y
_strict_state de tools/sl_cli.py, y deben dar el mismo veredicto. Solo biblioteca estandar, ASCII; ningun nombre de agente
como literal: los roles llegan por parametro (`copy_roles`, `guard_role`, `fixed_role`).

corpus(...) devuelve {etiqueta: bytes del archivo de estado}; valid_labels(copy_roles) es el veredicto esperado, escrito a mano (no
sale de ninguno de los dos lectores) para que una desviacion de los dos a la vez tambien falle."""

import json

H = "a" * 64


def _entry(role, alias=None, **over):
    e = {"path": "agents/%s.md" % role, "sha256": H, "written": H, "level": 5}
    if alias is not None:
        e["dest"] = "agents/%s.md" % alias
    e.update(over)
    return e


def _state(files, schema=2, **over):
    obj = {"schema": schema, "algorithm": "sha256", "eol": "lf", "files": files}
    obj.update(over)
    return obj


def _dump(obj):
    return (json.dumps(obj, indent=2) + "\n").encode("utf-8")


def corpus(copy_roles, guard_role, fixed_role, new_guard_roles=()):
    a, b, c = copy_roles   # los roles que copia el modo proyecto (tres desde que los agentes de planes y de documentacion llevan guarda)
    cases = {}

    def put(label, obj):
        cases[label] = obj if isinstance(obj, bytes) else _dump(obj)

    full2 = [_entry(r) for r in copy_roles]
    # esquema 2
    put("s2 vacio", _state([]))
    for n in range(1, len(copy_roles) + 1):
        put("s2 %d roles" % n, _state(full2[:n]))
    put("s2 uno de mas", _state(full2 + [_entry("inventado")]))
    put("s2 repetido", _state(full2[:2] + [dict(full2[0])]))
    put("s2 rol con guarda", _state([_entry(guard_role)] + full2[1:3]))
    put("s2 rol fijo", _state([_entry(fixed_role)] + full2[1:3]))
    # el estado de cinco entradas de antes (los agentes de planes y de documentacion ya llevan guarda): ya no es valido
    if new_guard_roles:
        put("s2 roles con guarda nuevos", _state(full2 + [_entry(r) for r in new_guard_roles]))
        put("s2 solo los roles con guarda nuevos", _state([_entry(r) for r in new_guard_roles]))
    put("s2 rol inventado", _state([_entry("inventado")]))
    put("s2 con dest", _state([_entry(a, a)]))
    # esquema 1 y desconocidos
    put("s1", _state([{"path": "agents/%s.md" % a, "sha256": H}], schema=1))
    put("s4", _state(full2[:2], schema=4))
    put("s2 como texto", _state(full2[:2], schema="2"))
    # esquema 3: dest = rol y alias validos
    put("s3 dest igual al rol", _state([_entry(r, r) for r in copy_roles], schema=3))
    put("s3 un alias", _state([_entry(a, "mapa-x"), _entry(b, b)], schema=3))
    put("s3 un alias por rol", _state([_entry(r, "alias-%d" % i) for i, r in enumerate(copy_roles)], schema=3))
    put("s3 alias de 64", _state([_entry(a, "z" * 64)], schema=3))
    put("s3 alias de 65", _state([_entry(a, "z" * 65)], schema=3))
    put("s3 alias de 1 letra", _state([_entry(a, "q")], schema=3))
    put("s3 alias con guion bajo", _state([_entry(a, "mi_agente-2")], schema=3))
    # esquema 3: alias invalidos
    put("s3 alias repetido", _state([_entry(a, "mapa-x"), _entry(b, "mapa-x")], schema=3))
    put("s3 alias con mayuscula", _state([_entry(a, "Mapa")], schema=3))
    put("s3 alias con digito inicial", _state([_entry(a, "1mapa")], schema=3))
    put("s3 alias con guion inicial", _state([_entry(a, "-mapa")], schema=3))
    put("s3 alias reservado", _state([_entry(a, "explore")], schema=3))
    put("s3 alias reservado guiones", _state([_entry(a, "general-purpose")], schema=3))
    put("s3 alias palabra YAML", _state([_entry(a, "yes")], schema=3))
    put("s3 alias palabra YAML null", _state([_entry(a, "null")], schema=3))
    put("s3 alias dispositivo", _state([_entry(a, "con")], schema=3))
    put("s3 alias dispositivo com1", _state([_entry(a, "com1")], schema=3))
    put("s3 alias igual a otro rol de la lista", _state([_entry(a, b), _entry(b, b)], schema=3))
    put("s3 alias igual a otro rol sin entrada", _state([_entry(a, c)], schema=3))
    put("s3 alias igual a un rol con guarda", _state([_entry(a, guard_role)], schema=3))
    put("s3 alias igual a un rol fijo", _state([_entry(a, fixed_role)], schema=3))
    put("s3 alias con un rol como palabra", _state([_entry(a, "mapa-" + b)], schema=3))
    put("s3 alias con un rol sin guion", _state([_entry(a, "x" + b)], schema=3))
    put("s3 alias que es el rol de otra entrada", _state([_entry(a, c), _entry(c, a)], schema=3))
    put("s3 alias de un rol en la entrada de otro", _state([_entry(a, "mapa-x"), _entry(b, "mapa-x2")], schema=3))
    # esquema 3: dest con otra forma
    put("s3 sin dest", _state([_entry(a)], schema=3))
    put("s3 dest numero", _state([_entry(a, a, dest=7)], schema=3))
    put("s3 dest lista", _state([_entry(a, a, dest=["agents/%s.md" % a])], schema=3))
    put("s3 dest nulo", _state([_entry(a, a, dest=None)], schema=3))
    put("s3 dest fuera de agents", _state([_entry(a, a, dest="rules/agentes.md")], schema=3))
    put("s3 dest absoluto", _state([_entry(a, a, dest="/agents/x.md")], schema=3))
    put("s3 dest con punto punto", _state([_entry(a, a, dest="agents/../x.md")], schema=3))
    put("s3 dest con barra invertida", _state([_entry(a, a, dest="agents\\x.md")], schema=3))
    put("s3 dest en subcarpeta", _state([_entry(a, a, dest="agents/x/y.md")], schema=3))
    put("s3 dest otra extension", _state([_entry(a, a, dest="agents/x.txt")], schema=3))
    put("s3 dest mayuscula en la extension", _state([_entry(a, a, dest="agents/x.MD")], schema=3))
    put("s3 dest con espacio", _state([_entry(a, a, dest="agents/x y.md")], schema=3))
    put("s3 dest con salto final", _state([_entry(a, a, dest="agents/x.md\n")], schema=3))
    # esquema 3: roles
    put("s3 rol con guarda", _state([_entry(guard_role, guard_role)], schema=3))
    put("s3 rol fijo", _state([_entry(fixed_role, fixed_role)], schema=3))
    put("s3 vacio", _state([], schema=3))
    put("s3 uno de mas", _state([_entry(r, r) for r in copy_roles] + [_entry("inventado", "inventado")], schema=3))
    put("s3 rol repetido", _state([_entry(a, "mapa-x"), _entry(a, "mapa-y")], schema=3))
    # path con otra forma
    for label, path in (("path con mayuscula", "agents/%s.md" % a.upper()), ("path con punto", "./agents/%s.md" % a),
                        ("path en subcarpeta", "agents/x/%s.md" % a), ("path sin agents", "%s.md" % a),
                        ("path con barra invertida", "agents\\%s.md" % a), ("path absoluto", "/agents/%s.md" % a),
                        ("path con punto punto", "agents/../agents/%s.md" % a), ("path de 80", "agents/" + "z" * 77 + ".md")):
        for schema in (2, 3):
            ent = _entry(a, a if schema == 3 else None, path=path)
            put("s%d %s" % (schema, label), _state([ent], schema=schema))
    # campos
    put("s2 level 0", _state([_entry(a, level=0)]))
    put("s2 level 6", _state([_entry(a, level=6)]))
    put("s2 level texto", _state([_entry(a, level="5")]))
    put("s2 level booleano", _state([_entry(a, level=True)]))
    put("s2 level decimal", _state([_entry(a, level=5.0)]))
    put("s2 level 1", _state([_entry(a, level=1)]))
    put("s2 written en mayuscula", _state([_entry(a, written="A" * 64)]))
    put("s2 written corto", _state([_entry(a, written="a" * 63)]))
    put("s2 sha256 corto", _state([_entry(a, sha256="a" * 63)]))
    put("s2 sha256 nulo", _state([_entry(a, sha256=None)]))
    put("s2 clave de mas en la entrada", _state([_entry(a, extra=1)]))
    put("s2 falta written", _state([{"path": "agents/%s.md" % a, "sha256": H, "level": 5}]))
    put("s2 clave de mas en la raiz", _state(full2[:2], extra=1))
    put("s2 algoritmo otro", _state(full2[:2], algorithm="sha1"))
    put("s2 eol otro", _state(full2[:2], eol="crlf"))
    put("s2 files no es lista", _state(full2[0]))
    put("s2 entrada no es objeto", _state(["x"]))
    put("raiz no es objeto", [1, 2])
    # texto crudo
    good = _dump(_state(full2[:2])).decode("utf-8")
    put("crudo con BOM", b"\xef\xbb\xbf" + good.encode("utf-8"))
    put("crudo con __type", good.replace('"eol": "lf",', '"eol": "lf",\n  "__type": "x",').encode("utf-8"))
    put("crudo con __type escapado", good.replace('"eol": "lf",', '"eol": "lf",\n  "\\u005f_type": "x",').encode("utf-8"))
    put("crudo vacio", b"")
    put("crudo no JSON", b"{no")
    put("crudo con NaN", good.replace('"level": 5', '"level": NaN', 1).encode("utf-8"))
    put("crudo con espacios y LF", ("\n\n" + good + "\n\n").encode("utf-8"))
    put("crudo de mas de 1 MiB", good.encode("utf-8") + b" " * (1048576 + 1))
    return cases


def known_asymmetries(copy_roles):
    """Estados que Read-State acepta y _strict_state rechaza A PROPOSITO: una clave repetida (PowerShell 5.1 deja ganar a la
    ultima; el lector estricto decide un borrado y la rechaza). Es la unica asimetria medida por el corpus: el UTF-8 no estricto
    y el JSON laxo de PowerShell 5.1 tambien pueden diferir y no estan medidos. {etiqueta: bytes}. No entran en `corpus`."""
    good = _dump(_state([_entry(r) for r in copy_roles[:2]])).decode("utf-8")
    return {
        "clave repetida en la raiz": good.replace('"eol": "lf",', '"eol": "lf",\n  "eol": "lf",').encode("utf-8"),
        "clave repetida en la entrada": good.replace('"level": 5', '"level": 5,\n      "level": 4', 1).encode("utf-8"),
    }


def valid_labels(copy_roles):
    """Etiquetas que deben valer (veredicto esperado a mano)."""
    ok = {"s2 %d roles" % n for n in range(1, len(copy_roles) + 1)}
    ok |= {"s3 dest igual al rol", "s3 un alias", "s3 un alias por rol", "s3 alias de 64", "s3 alias de 1 letra",
           "s3 alias con guion bajo", "s3 alias con un rol sin guion", "s3 alias de un rol en la entrada de otro", "s2 level 1",
           "crudo con espacios y LF", "crudo con BOM"}
    return ok
