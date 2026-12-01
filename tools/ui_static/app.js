/* synclayer ui: pagina base, panel de configuracion (T8) y paneles de ensayo y reporte (T9). Sin dependencias ni
   recursos externos.
   Los textos van en tres catalogos con escapes unicode (el archivo es ASCII). Toda salida entra con textContent. */
"use strict";
(function () {
  var TEXTS = {
    app_title: "SyncLayer",
    target_kind_label: "Tipo de destino:",
    target_path_label: "Ruta del destino:",
    kind_temporary: "carpeta temporal",
    kind_given: "carpeta indicada",
    kind_user_dir: "carpeta de usuario",
    kind_unknown: "desconocido",
    user_dir_warning: "Atenci\u00f3n: est\u00e1s editando la carpeta de usuario de Claude Code. Los cambios afectan a la instalaci\u00f3n que usas.",
    config_title: "Configuraci\u00f3n",
    config_intro: "Edita el archivo synclayer-config.json del destino. El instalador (install.ps1) es quien decide: esta p\u00e1gina valida antes de guardar y la comprobaci\u00f3n definitiva es un ensayo con -DryRun.",
    level_label: "Nivel de esfuerzo",
    level_hint: "Consulta la secci\u00f3n \u00abNiveles\u00bb del README para ver qu\u00e9 cambia en cada nivel.",
    level_default: "Por defecto (%s)",
    plans_label: "Carpeta de planes (plans_dir)",
    plans_name: "Carpeta de planes",
    plans_hint: "Vac\u00edo = la carpeta por defecto (%s). Letras min\u00fasculas, n\u00fameros, guion y guion bajo, hasta cuatro niveles separados por barra.",
    aliases_legend: "Alias de agentes",
    aliases_hint: "Un campo por rol. Vac\u00edo = sin alias. Un alias no puede coincidir con un rol ni con un agente integrado de Claude Code.",
    btn_validate: "Validar",
    btn_save: "Guardar",
    btn_reload: "Recargar",
    btn_confirm: "Reemplazar el archivo",
    btn_cancel: "Cancelar",
    confirm_text: "El archivo actual no es v\u00e1lido. \u00bfReemplazarlo con lo del formulario? El contenido anterior se pierde.",
    loading: "Cargando...",
    file_ausente: "No hay archivo de configuraci\u00f3n: se crear\u00e1 al guardar.",
    file_valido: "Archivo de configuraci\u00f3n le\u00eddo.",
    file_invalido: "El archivo de configuraci\u00f3n actual no es v\u00e1lido; al guardar se reemplazar\u00e1, con confirmaci\u00f3n.",
    file_unknown: "Estado del archivo de configuraci\u00f3n desconocido.",
    file_blocked: "No se puede reemplazar; revisa el destino.",
    reason_prefix: "Motivo: ",
    validate_ok: "La configuraci\u00f3n es v\u00e1lida para esta p\u00e1gina. El instalador es quien decide: comprueba con un ensayo.",
    save_ok: "Configuraci\u00f3n guardada.",
    conflict_text: "El archivo cambi\u00f3, recarga para ver la versi\u00f3n actual.",
    problems_summary: "Hay campos con problemas. Revisa el mensaje junto a cada campo.",
    network_error: "No se pudo contactar con el servidor. Comprueba que sigue en marcha.",
    no_token: "Falta el token en la direcci\u00f3n. Abre la direcci\u00f3n completa que imprimi\u00f3 el servidor al arrancar.",
    unknown_error: "Error no reconocido (estado %s).",
    unknown_reason: "motivo no reconocido",
    load_failed: "No se pudo cargar la configuraci\u00f3n.",
    dryrun_title: "Ensayo (-DryRun)",
    dryrun_intro: "Ejecuta install.ps1 con -DryRun sobre el destino: muestra lo que har\u00eda el instalador sin escribir nada. Ejec\u00fatalo despu\u00e9s de guardar: solo un resultado posterior al guardado es la comprobaci\u00f3n definitiva de la configuraci\u00f3n guardada.",
    dryrun_stale: "Este resultado es anterior al guardado de la configuraci\u00f3n: vuelve a ejecutar el ensayo.",
    btn_dryrun: "Ejecutar el ensayo",
    report_title: "Reporte de uso",
    report_intro: "Genera el reporte de uso de subagentes y lo muestra aqu\u00ed; no escribe ning\u00fan archivo.",
    report_kind_label: "Tipo de reporte",
    report_kind_global: "Global",
    report_kind_project: "Proyecto",
    report_project_off: "El reporte de proyecto no est\u00e1 disponible: %s",
    report_lang_label: "Idioma del reporte",
    report_lang_es: "Espa\u00f1ol",
    report_lang_en: "Ingl\u00e9s",
    report_since_label: "Desde (AAAA-MM-DD)",
    report_until_label: "Hasta (AAAA-MM-DD)",
    report_dates_hint: "Vac\u00edo = el valor por defecto de la herramienta. Fechas UTC con el formato AAAA-MM-DD.",
    report_all_label: "Todo el historial (sin fechas)",
    report_all_warning: "Todo el historial puede tardar varios minutos. No cierres la p\u00e1gina mientras corre.",
    btn_report: "Generar el reporte",
    out_stdout: "Salida",
    out_stderr: "Errores (stderr)",
    running_dryrun: "Ejecutando el ensayo...",
    running_report: "Generando el reporte...",
    job_done: "Terminado.",
    exit_line: "C\u00f3digo de salida %s:",
    exit_unknown: "C\u00f3digo %s: sin significado documentado.",
    cut_warning: "Salida recortada: se muestra solo el principio de cada flujo.",
    page_timeout: "La p\u00e1gina dej\u00f3 de esperar la respuesta. El servidor puede seguir trabajando: si el siguiente intento da \u00abUn proceso anterior sigue sin terminar\u00bb, reinicia el servidor.",
    panel_off: "Panel deshabilitado: %s",
    panel_reason_no_powershell: "No se encontr\u00f3 Windows PowerShell en su ruta del sistema.",
    panel_reason_no_claude_dir: "El servidor se arranc\u00f3 sin --claude-dir.",
    panel_reason_no_project_dir: "El servidor se arranc\u00f3 sin --project-dir.",
    panel_reason_unknown: "No se indic\u00f3 el motivo.",
    dryrun_exit_0: "Sin problemas, incluido \u00abnada que hacer\u00bb. No se escribi\u00f3 nada.",
    dryrun_exit_1: "Uso o entorno: la configuraci\u00f3n o el destino no son v\u00e1lidos, o hubo un error no previsto. No se escribi\u00f3 nada.",
    dryrun_exit_2: "El origen no coincide con el manifiesto. No se escribi\u00f3 nada.",
    dryrun_exit_3: "Hay archivos modificados a mano en el destino: una instalaci\u00f3n real pedir\u00eda -Force. No se escribi\u00f3 nada.",
    dryrun_exit_4: "Fall\u00f3 la copia, la verificaci\u00f3n posterior o la escritura del estado.",
    report_exit_0: "El reporte se gener\u00f3.",
    report_exit_1: "Fall\u00f3 el entorno o los datos (por ejemplo, una carpeta que no existe).",
    report_exit_2: "Uso incorrecto de la herramienta: par\u00e1metros no v\u00e1lidos.",
    report_exit_3: "Esquema desconocido o demasiados archivos da\u00f1ados."
  };

  /* Un mensaje por codigo de error del servidor (ERROR_CODES), incluidos los del ensayo y el reporte. */
  var ERRORS = {
    bad_request: "La petici\u00f3n no es v\u00e1lida.",
    unauthorized: "El token es incorrecto o falta: abre de nuevo la direcci\u00f3n que imprimi\u00f3 el servidor.",
    forbidden_host: "El servidor rechaz\u00f3 el nombre de host: usa la direcci\u00f3n con 127.0.0.1 que imprimi\u00f3.",
    forbidden_origin: "El servidor rechaz\u00f3 el origen de la petici\u00f3n.",
    forbidden: "El servidor rechaz\u00f3 la petici\u00f3n.",
    not_found: "No se encontr\u00f3 la ruta pedida.",
    method_not_allowed: "M\u00e9todo no permitido.",
    busy: "Hay otro trabajo en curso: espera a que termine y vuelve a intentar.",
    length_required: "Falta la longitud del cuerpo de la petici\u00f3n.",
    payload_too_large: "El cuerpo de la petici\u00f3n es demasiado grande.",
    unsupported_media_type: "Tipo de contenido no admitido.",
    internal_error: "Error interno del servidor.",
    not_implemented: "Funci\u00f3n no implementada.",
    invalid_config: "La configuraci\u00f3n no es v\u00e1lida: revisa los campos.",
    conflict: "El archivo cambi\u00f3 desde que se carg\u00f3: recarga para ver la versi\u00f3n actual.",
    invalid_file: "El archivo actual no es v\u00e1lido: confirma el reemplazo para guardar.",
    config_serialize: "La configuraci\u00f3n no se pudo serializar.",
    config_target: "La carpeta de destino no existe o no es una carpeta.",
    config_link: "Un enlace o junction impide la operaci\u00f3n.",
    config_not_file: "El destino de la configuraci\u00f3n no es un archivo normal.",
    config_unreadable: "No se pudo leer el archivo de configuraci\u00f3n.",
    config_hardlink: "El archivo de configuraci\u00f3n tiene m\u00e1s de un enlace duro.",
    config_tmp_create: "No se pudo crear el archivo temporal.",
    config_write: "No se pudo grabar el archivo temporal.",
    config_replace: "No se pudo reemplazar el archivo de configuraci\u00f3n.",
    config_changed: "La carpeta de destino cambi\u00f3 durante la operaci\u00f3n: reintenta.",
    config_manifest: "No se pudo leer el manifiesto del repositorio.",
    config_bad_argument: "Argumento no v\u00e1lido.",
    panel_disabled: "Este panel est\u00e1 deshabilitado.",
    invalid_claude_dir: "La carpeta de datos de Claude indicada al arrancar no es v\u00e1lida.",
    invalid_project_dir: "La carpeta de proyecto indicada al arrancar no es v\u00e1lida.",
    invalid_path: "La carpeta de destino no es v\u00e1lida para ejecutar el ensayo.",
    bad_kind: "Tipo de reporte no v\u00e1lido.",
    bad_lang: "Idioma no v\u00e1lido.",
    bad_date: "Fecha no v\u00e1lida: usa AAAA-MM-DD.",
    bad_all: "Valor no v\u00e1lido para el historial completo.",
    bad_window: "La ventana de fechas no es v\u00e1lida.",
    job_timeout: "El proceso super\u00f3 el tiempo l\u00edmite y se detuvo.",
    job_hung: "El proceso no respondi\u00f3 a tiempo.",
    job_hung_busy: "Un proceso anterior sigue sin terminar: reinicia el servidor.",
    output_truncated: "La salida super\u00f3 el tope permitido y se descart\u00f3.",
    job_failed: "No se pudo ejecutar el proceso."
  };

  /* Los textos fijos de arranque que el servidor manda en `reason` de un panel (ui_server, MSG_NO_*) -> clave de TEXTS. */
  var PANEL_REASONS = {
    "no se encontro Windows PowerShell en su ruta fija del sistema": "panel_reason_no_powershell",
    "falta --claude-dir": "panel_reason_no_claude_dir",
    "falta --project-dir": "panel_reason_no_project_dir"
  };

  /* Motivos de problema de configuracion, de lectura, de error y de destino (ui_config). Una misma clave sirve a
     varios sitios: el texto es corto y vale para el campo o para el archivo. */
  var REASONS = {
    not_object: "debe ser un objeto",
    unknown_role: "incluye un rol que no existe",
    not_text: "debe ser texto",
    bad_shape: "la forma no es v\u00e1lida: revisa los caracteres y la longitud permitidos",
    yaml_word: "es una palabra reservada de YAML",
    windows_reserved: "es un nombre reservado de Windows",
    builtin_agent: "coincide con un agente integrado de Claude Code",
    is_role_name: "coincide con el nombre de un rol",
    contains_role_name: "contiene el nombre de un rol",
    duplicate_alias: "est\u00e1 repetido en otro rol",
    manifest_collision: "choca con un archivo del manifiesto",
    type_marker: "contiene un texto que el instalador no admite",
    invalid: "valor no v\u00e1lido: usa un entero de 1 a 5",
    unknown_key: "hay una clave desconocida",
    unreadable: "no se pudo leer",
    link: "es un enlace o junction",
    not_file: "no es un archivo normal",
    too_large: "es demasiado grande",
    not_utf8: "no est\u00e1 en UTF-8",
    empty: "est\u00e1 vac\u00edo",
    bad_json: "no es JSON v\u00e1lido",
    duplicate_key: "tiene una clave repetida",
    invalid_config: "su contenido no es v\u00e1lido",
    serialize: "no se pudo serializar",
    target: "la carpeta de destino no es v\u00e1lida",
    hardlink: "tiene m\u00e1s de un enlace duro",
    conflict: "cambi\u00f3 desde que se ley\u00f3",
    invalid_file: "el archivo actual no es v\u00e1lido",
    tmp_create: "no se pudo crear el archivo temporal",
    write: "no se pudo grabar",
    replace: "no se pudo reemplazar",
    changed: "la carpeta cambi\u00f3 durante la operaci\u00f3n",
    manifest: "no se pudo leer el manifiesto",
    bad_argument: "argumento no v\u00e1lido",
    missing: "la carpeta no existe",
    not_dir: "no es una carpeta",
    root: "es la ra\u00edz de una unidad",
    user_dir: "es la carpeta de usuario y no se permiti\u00f3 editarla"
  };

  var token = "";
  var state = null;
  var etag = "";
  var fileStatus = "";
  var loaded = false;
  var pending = false;
  var blocked = false;
  var generation = 0;
  var fields = {};
  var roleOrder = [];
  var jobRunning = false;
  /* Plazo de la pagina por trabajo (ms): la espera del servidor (120 + 20 s y 900 + 20 s) mas 10 s. Tiene que ser
     ESTRICTAMENTE mayor: el reloj de la pagina arranca antes que el del servidor y, con un plazo igual, el aborto
     ganaria siempre al 504 job_hung. */
  var LIMITS = { dryrun: 150000, report: 930000 };
  /* Identificadores del DOM de cada panel de trabajo y prefijo de sus significados de codigo de salida. */
  var VIEWS = {
    dryrun: { panel: "panel-dryrun", button: "btn-dryrun", status: "dryrun-status", code: "dryrun-code",
      stale: "dryrun-stale", cut: "dryrun-cut", out: "dryrun-stdout", err: "dryrun-stderr", exit: "dryrun_exit_", running: "running_dryrun" },
    report: { panel: "panel-report", button: "btn-report", status: "report-status", code: "report-code",
      cut: "report-cut", out: "report-stdout", err: "report-stderr", exit: "report_exit_", running: "running_report" }
  };

  /* Salida de un proceso: los controles bidi (U+061C, U+200E, U+200F, U+202A a U+202E, U+2066 a U+2069), NUL y los C0 y
     C1 (salvo salto de linea, retorno y tabulador) salen como el texto <U+XXXX> (cuatro cifras hexadecimales). */
  var UNSAFE_CHARS = /[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/g;
  function visibleEscapes(text) {
    return text.replace(UNSAFE_CHARS, function (ch) {
      return "<U+" + ("0000" + ch.charCodeAt(0).toString(16).toUpperCase()).slice(-4) + ">";
    });
  }

  function $(id) { return document.getElementById(id); }
  function own(obj, key) { return Object.prototype.hasOwnProperty.call(obj, key); }
  function fmt(template, value) { return template.split("%s").join(String(value)); }
  function reasonText(reason) {
    return typeof reason === "string" && own(REASONS, reason) ? REASONS[reason] : TEXTS.unknown_reason;
  }
  function errorText(code, status) {
    if (typeof code === "string" && own(ERRORS, code)) { return ERRORS[code]; }
    return fmt(TEXTS.unknown_error, typeof status === "number" ? status : 0);
  }
  function errorCode(res) {
    return res.body !== null && typeof res.body.error === "string" ? res.body.error : "";
  }
  function failureText(res) {
    if (res.status === 0) { return res.aborted === true ? TEXTS.page_timeout : TEXTS.network_error; }
    if (errorCode(res) === "panel_disabled") {
      return ERRORS.panel_disabled + " " + panelReasonText(res.body.reason);
    }
    return errorText(errorCode(res), res.status);
  }
  function isOk(res) { return res.status === 200 && res.body !== null && res.body.ok === true; }

  /* El fragmento de la direccion trae el valor; se guarda solo en esta variable y se quita de la barra. */
  function readToken() {
    var m = /^#t=([A-Za-z0-9_-]+)$/.exec(location.hash);
    if (m) { token = m[1]; }
    if (location.hash !== "") { history.replaceState(null, "", location.pathname); }
  }

  /* Unica puerta de red: devuelve siempre {status, body}; status 0 = fallo de red (aborted: la pagina agoto su plazo);
     body null si no es un objeto JSON. limitMs es el plazo de la pagina; sin el, la peticion no vence. */
  function api(method, path, body, limitMs) {
    var opts = { method: method, headers: {}, cache: "no-store", credentials: "omit", redirect: "error" };
    var controller = new AbortController();
    var timedOut = false;
    var timer = null;
    opts.signal = controller.signal;
    opts.headers["X-SyncLayer-Token"] = token;
    if (method === "POST") {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body === undefined ? {} : body);
    }
    if (typeof limitMs === "number") {
      timer = setTimeout(function () { timedOut = true; controller.abort(); }, limitMs);
    }
    function done() { if (timer !== null) { clearTimeout(timer); } }
    return fetch(path, opts).then(function (resp) {
      return resp.text().then(function (raw) {
        done();
        var parsed = null;
        try { parsed = JSON.parse(raw); } catch (e) { parsed = null; }
        if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) { parsed = null; }
        return { status: resp.status, body: parsed };
      }, function () {
        done();
        return { status: 0, body: null, aborted: timedOut };
      });
    }, function () {
      done();
      return { status: 0, body: null, aborted: timedOut };
    });
  }

  function setStatus(message, kind) {
    var el = $("status");
    el.textContent = message;
    el.className = "status " + kind;
  }

  function refreshButtons() {
    $("btn-validate").disabled = pending || jobRunning || !loaded;
    $("btn-save").disabled = pending || jobRunning || !loaded || blocked;
    $("btn-reload").disabled = pending || token === "";
    $("btn-confirm").disabled = pending || jobRunning;
    $("btn-cancel").disabled = pending;
    refreshJobs();
  }
  function setPending(value) { pending = value; refreshButtons(); }

  function translateStatic() {
    var nodes = document.querySelectorAll("[data-t]");
    Array.prototype.forEach.call(nodes, function (el) {
      var key = el.getAttribute("data-t");
      el.textContent = own(TEXTS, key) ? TEXTS[key] : "";
    });
  }

  function showTarget(target) {
    var kinds = { temporary: "kind_temporary", given: "kind_given", user_dir: "kind_user_dir" };
    var kind = typeof target.kind === "string" && own(kinds, target.kind) ? target.kind : "";
    $("target-kind").textContent = kind === "" ? TEXTS.kind_unknown : TEXTS[kinds[kind]];
    $("target-path").textContent = typeof target.path === "string" ? target.path : "";
    var warning = $("target-warning");
    if (target.kind === "user_dir") {
      warning.textContent = TEXTS.user_dir_warning;
      warning.hidden = false;
    } else {
      warning.textContent = "";
      warning.hidden = true;
    }
  }

  /* La pista del campo siempre lo describe; el mensaje de error se suma solo mientras hay un problema. */
  function describe(field, withError) {
    if (field.input === null) { return; }
    var ids = [];
    if (field.hint) { ids.push(field.hint); }
    if (withError) { ids.push(field.error.id); }
    if (ids.length > 0) { field.input.setAttribute("aria-describedby", ids.join(" ")); }
    else { field.input.removeAttribute("aria-describedby"); }
  }

  function buildForm(info) {
    var defaults = info.defaults !== null && typeof info.defaults === "object" ? info.defaults : {};
    var select = $("f-level");
    select.textContent = "";
    var first = document.createElement("option");
    first.value = "";
    first.textContent = fmt(TEXTS.level_default, defaults.level);
    select.appendChild(first);
    for (var n = 1; n <= 5; n += 1) {
      var option = document.createElement("option");
      option.value = String(n);
      option.textContent = String(n);
      select.appendChild(option);
    }
    $("hint-plans").textContent = fmt(TEXTS.plans_hint, defaults.plans_dir);
    fields = {};
    fields.level = { input: select, error: $("err-level"), hint: "hint-level" };
    fields.plans_dir = { input: $("f-plans"), error: $("err-plans"), hint: "hint-plans" };
    fields.aliases = { input: null, error: $("err-aliases"), hint: "hint-aliases" };
    var box = $("aliases");
    box.textContent = "";
    roleOrder = [];
    var roles = Array.isArray(info.roles) ? info.roles : [];
    roles.forEach(function (role, i) {
      if (typeof role !== "string") { return; }
      var row = document.createElement("div");
      row.className = "field";
      var label = document.createElement("label");
      label.htmlFor = "f-alias-" + i;
      label.textContent = role;
      var input = document.createElement("input");
      input.type = "text";
      input.id = "f-alias-" + i;
      input.autocomplete = "off";
      input.spellcheck = false;
      input.maxLength = 64;
      var err = document.createElement("p");
      err.id = "err-alias-" + i;
      err.className = "field-error";
      err.hidden = true;
      row.appendChild(label);
      row.appendChild(input);
      row.appendChild(err);
      box.appendChild(row);
      fields["aliases." + role] = { input: input, error: err, hint: "hint-aliases" };
      roleOrder.push(role);
    });
    Object.keys(fields).forEach(function (key) { describe(fields[key], false); });
  }

  function fillForm(data) {
    var ok = data !== null && typeof data === "object";
    $("f-level").value = ok && typeof data.level === "number" ? String(data.level) : "";
    $("f-plans").value = ok && typeof data.plans_dir === "string" ? data.plans_dir : "";
    var aliases = ok && data.aliases !== null && typeof data.aliases === "object" ? data.aliases : {};
    roleOrder.forEach(function (role) {
      fields["aliases." + role].input.value = own(aliases, role) && typeof aliases[role] === "string" ? aliases[role] : "";
    });
  }

  /* Un campo vacio no se envia: el instalador usa su valor por defecto. */
  function readForm() {
    var data = {};
    var level = $("f-level").value;
    if (level !== "") { data.level = parseInt(level, 10); }
    var plans = $("f-plans").value;
    if (plans !== "") { data.plans_dir = plans; }
    var aliases = Object.create(null);  /* sin prototipo: un rol llamado __proto__ conserva su alias */
    var any = false;
    roleOrder.forEach(function (role) {
      var value = fields["aliases." + role].input.value;
      if (value !== "") { aliases[role] = value; any = true; }
    });
    if (any) { data.aliases = aliases; }
    return data;
  }

  function clearProblems() {
    Object.keys(fields).forEach(function (key) {
      var field = fields[key];
      field.error.textContent = "";
      field.error.hidden = true;
      if (field.input !== null) {
        field.input.removeAttribute("aria-invalid");
        describe(field, false);
      }
    });
    var list = $("general-errors");
    list.textContent = "";
    list.hidden = true;
  }

  /* problems: [[campo, motivo], ...]. Se muestra el texto del catalogo, nunca el valor recibido. */
  function fieldOrder() {
    return ["level", "plans_dir"].concat(roleOrder.map(function (role) { return "aliases." + role; }));
  }

  /* Etiqueta de un problema del archivo (sin campo): el nombre del campo se muestra solo como texto. */
  function problemLabel(name) {
    if (name === "aliases") { return TEXTS.aliases_legend; }
    if (name === "level") { return TEXTS.level_label; }
    if (name === "plans_dir") { return TEXTS.plans_name; }
    if (typeof name === "string" && (own(fields, name) || /^aliases\.[A-Za-z0-9_-]{1,64}$/.test(name))) { return name; }
    return TEXTS.config_title;
  }

  function showProblems(problems, generalOnly) {
    var list = $("general-errors");
    (Array.isArray(problems) ? problems : []).forEach(function (pair) {
      if (!Array.isArray(pair) || pair.length !== 2) { return; }
      var message = reasonText(pair[1]);
      var name = pair[0];
      if (!generalOnly && typeof name === "string" && own(fields, name)) {
        var field = fields[name];
        field.error.textContent = field.error.hidden ? message : field.error.textContent + "; " + message;
        field.error.hidden = false;
        if (field.input !== null) {
          field.input.setAttribute("aria-invalid", "true");
          describe(field, true);
        }
        return;
      }
      var item = document.createElement("li");
      item.textContent = problemLabel(name) + ": " + message;
      list.appendChild(item);
      list.hidden = false;
    });
    /* El foco va al primer campo con error en el orden del documento, no al primero que llego en la respuesta. */
    var order = fieldOrder();
    for (var i = 0; i < order.length; i += 1) {
      var candidate = fields[order[i]];
      if (own(fields, order[i]) && candidate.input !== null && candidate.input.getAttribute("aria-invalid") === "true") {
        candidate.input.focus();
        break;
      }
    }
  }

  /* El foco va a Cancelar: la accion destructiva no queda a un Enter de distancia. */
  function showConfirm() {
    if (blocked) { return; }
    $("confirm-box").hidden = false;
    $("btn-cancel").focus();
  }
  function hideConfirm() { $("confirm-box").hidden = true; }

  function applyConfig(body) {
    var status = typeof body.status === "string" ? body.status : "";
    etag = typeof body.etag === "string" ? body.etag : "";
    loaded = etag !== "";
    fileStatus = status;
    /* El servidor nunca reemplaza un destino que es enlace, no es archivo o no se puede leer (etag "ilegible"). */
    blocked = status === "invalido" && (etag === "ilegible" || body.reason === "link" || body.reason === "not_file" ||
      body.reason === "unreadable");
    var summary = status === "ausente" ? TEXTS.file_ausente : status === "valido" ? TEXTS.file_valido :
      blocked ? TEXTS.file_blocked : status === "invalido" ? TEXTS.file_invalido : TEXTS.file_unknown;
    if (status === "invalido") { summary += " " + TEXTS.reason_prefix + reasonText(body.reason) + "."; }
    $("file-state").textContent = summary;
    fillForm(status === "invalido" ? null : body.data);
    if (status === "invalido") { showProblems(body.problems, true); }
    refreshButtons();
  }

  /* Mientras carga, Validar, Guardar y Recargar quedan deshabilitados; una respuesta de una carga vieja se descarta. */
  function load() {
    generation += 1;
    var mine = generation;
    setPending(true);
    setStatus(TEXTS.loading, "info");
    hideConfirm();
    clearProblems();
    return Promise.all([api("GET", "/api/state"), api("GET", "/api/config")]).then(function (results) {
      if (mine !== generation) { return; }
      var st = results[0];
      var cf = results[1];
      if (!isOk(st)) {
        state = null;
        buildReportForm();
        loaded = false;
        blocked = false;
        refreshButtons();
        setStatus(failureText(st), "error");
        return;
      }
      state = st.body;
      showTarget(state.target !== null && typeof state.target === "object" ? state.target : {});
      buildForm(state);
      buildReportForm();
      if (!isOk(cf)) {
        loaded = false;
        blocked = false;
        refreshButtons();
        setStatus(TEXTS.load_failed + " " + failureText(cf), "error");
        return;
      }
      applyConfig(cf.body);
      setStatus("", "info");
    }).catch(function () {
      if (mine !== generation) { return; }
      loaded = false;
      blocked = false;
      setStatus(fmt(TEXTS.unknown_error, 0), "error");
    }).finally(function () {
      if (mine === generation) { setPending(false); }
    });
  }

  function onUnexpected() {
    setPending(false);
    setStatus(fmt(TEXTS.unknown_error, 0), "error");
  }

  function handleFailure(res) {
    var code = errorCode(res);
    if (res.status === 400 && code === "invalid_config") {
      showProblems(res.body.problems, false);
      setStatus(TEXTS.problems_summary, "error");
      return;
    }
    if (code === "conflict") {
      setStatus(TEXTS.conflict_text, "error");
      $("btn-reload").focus();
      return;
    }
    if (code === "config_not_file" || code === "config_link" || code === "config_unreadable" ||
        code === "config_hardlink" || code === "config_target") {
      blocked = true;
      hideConfirm();
      refreshButtons();
      $("file-state").textContent = TEXTS.file_blocked;
      setStatus(TEXTS.file_blocked + " " + failureText(res), "error");
      $("status").focus();
      return;
    }
    if (code === "invalid_file") {
      fileStatus = "invalido";
      setStatus(errorText(code, res.status), "error");
      showConfirm();
      return;
    }
    setStatus(failureText(res), "error");
  }

  function validate() {
    clearProblems();
    setPending(true);
    api("POST", "/api/config/validate", readForm()).then(function (res) {
      setPending(false);
      if (isOk(res)) { setStatus(TEXTS.validate_ok, "ok"); return; }
      handleFailure(res);
    }).catch(onUnexpected);
  }

  function save(replace) {
    if (blocked) { setStatus(TEXTS.file_blocked, "error"); $("status").focus(); return; }
    var data = readForm();
    data.etag = etag;
    data.replace_invalid = replace === true;
    clearProblems();
    hideConfirm();
    setPending(true);
    api("POST", "/api/config/save", data).then(function (res) {
      setPending(false);
      if (isOk(res) && typeof res.body.etag === "string") {
        etag = res.body.etag;
        fileStatus = "valido";
        $("file-state").textContent = TEXTS.file_valido;
        markDryrunStale();
        setStatus(TEXTS.save_ok, "ok");
        $("status").focus();
        return;
      }
      handleFailure(res);
    }).catch(onUnexpected);
  }

  function requestSave() {
    if (blocked) { setStatus(TEXTS.file_blocked, "error"); $("status").focus(); return; }
    if (fileStatus === "invalido") { clearProblems(); showConfirm(); return; }
    save(false);
  }

  /* --- Paneles de ensayo y de reporte (T9): un solo trabajo a la vez --- */

  function fillPre(id, text) {
    $(id).textContent = visibleEscapes(text);
  }

  function setJobStatus(view, message, kind) {
    $(view.status).textContent = message;
    $(view.status).className = "status " + kind;
  }

  function clearView(view) {
    fillPre(view.out, "");
    fillPre(view.err, "");
    $(view.code).textContent = "";
    $(view.cut).hidden = true;
    if (view.stale) { $(view.stale).hidden = true; }
    setJobStatus(view, "", "info");
  }

  /* Un ensayo hecho antes de guardar no refleja lo guardado: se marca como anterior, no se borra. */
  function markDryrunStale() {
    $(VIEWS.dryrun.stale).hidden = $(VIEWS.dryrun.status).textContent === "";
  }

  function showOff(id, text) {
    $(id).textContent = text;
    $(id).hidden = text === "";
  }

  /* El estado de un panel sale de /api/state (panels); sin estado cargado, deshabilitado y sin motivo. */
  function panelState(key) {
    var panels = state !== null && state.panels !== null && typeof state.panels === "object" ? state.panels : {};
    var item = own(panels, key) ? panels[key] : null;
    if (item === null || typeof item !== "object") { return { enabled: false, reason: null }; }
    return { enabled: item.enabled === true, reason: typeof item.reason === "string" ? item.reason : null };
  }

  function panelReasonText(reason) {
    if (typeof reason === "string" && own(PANEL_REASONS, reason)) { return TEXTS[PANEL_REASONS[reason]]; }
    return TEXTS.panel_reason_unknown;
  }

  function reportKind() { return $("f-report-kind").value === "project" ? "project" : "global"; }
  function reportPanelKey() { return reportKind() === "project" ? "report_project" : "report_global"; }

  /* Habilita o deshabilita los dos botones y los controles del reporte: con un trabajo en curso, nada de lo que
     lanza otro trabajo queda activo; con un panel deshabilitado, su boton queda apagado y su motivo visible. */
  function refreshJobs() {
    var dry = panelState("dryrun");
    var rep = panelState(reportPanelKey());
    var project = panelState("report_project");
    var all = $("f-report-all").checked;
    var reportAny = panelState("report_global").enabled || project.enabled;
    $("btn-dryrun").disabled = jobRunning || pending || !dry.enabled;
    $("btn-report").disabled = jobRunning || !rep.enabled;
    $("f-report-kind").disabled = jobRunning || !reportAny;
    $("f-report-lang").disabled = jobRunning || !rep.enabled;
    $("f-report-all").disabled = jobRunning || !rep.enabled;
    $("f-report-since").disabled = jobRunning || !rep.enabled || all;
    $("f-report-until").disabled = jobRunning || !rep.enabled || all;
    $("report-all-warning").hidden = !$("f-report-all").checked;
    showOff("dryrun-off", state !== null && !dry.enabled ? fmt(TEXTS.panel_off, panelReasonText(dry.reason)) : "");
    showOff("report-off", state !== null && !rep.enabled ? fmt(TEXTS.panel_off, panelReasonText(rep.reason)) : "");
    showOff("report-project-off", state !== null && panelState("report_global").enabled && !project.enabled ?
      fmt(TEXTS.report_project_off, panelReasonText(project.reason)) : "");
  }

  function setJobRunning(value, panelId) {
    jobRunning = value;
    ["panel-dryrun", "panel-report"].forEach(function (id) {
      $(id).setAttribute("aria-busy", value && id === panelId ? "true" : "false");
    });
    refreshButtons();
  }

  /* La opcion de proyecto solo existe si el servidor dice que el panel esta habilitado. */
  function buildReportForm() {
    var select = $("f-report-kind");
    var previous = select.value;
    select.textContent = "";
    var option = document.createElement("option");
    option.value = "global";
    option.textContent = TEXTS.report_kind_global;
    select.appendChild(option);
    if (panelState("report_project").enabled) {
      option = document.createElement("option");
      option.value = "project";
      option.textContent = TEXTS.report_kind_project;
      select.appendChild(option);
    }
    select.value = previous;
    if (select.value !== previous) { select.value = "global"; }
  }

  /* El significado sale solo del catalogo: un codigo que no esta ahi muestra el numero y nada mas. */
  function exitText(prefix, code) {
    if (code === null) { return fmt(TEXTS.exit_unknown, "?"); }
    var key = prefix + String(code);
    if (own(TEXTS, key)) { return fmt(TEXTS.exit_line, code) + " " + TEXTS[key]; }
    return fmt(TEXTS.exit_unknown, code);
  }

  function showJobResult(view, res) {
    if (!isOk(res)) {
      setJobStatus(view, failureText(res), "error");
      return;
    }
    var body = res.body;
    var code = typeof body.code === "number" && Math.floor(body.code) === body.code ? body.code : null;
    fillPre(view.out, typeof body.stdout === "string" ? body.stdout : "");
    fillPre(view.err, typeof body.stderr === "string" ? body.stderr : "");
    $(view.cut).hidden = body.cut !== true;
    $(view.code).textContent = exitText(view.exit, code);
    setJobStatus(view, TEXTS.job_done, code === 0 ? "ok" : "error");
  }

  /* El foco solo vuelve al boton si sigue donde lo dejo el usuario: en el boton, en el cuerpo o dentro del panel. */
  function focusIsFree(view) {
    var active = document.activeElement;
    return active === null || active === document.body || active === $(view.button) ||
      $(view.panel).contains(active);
  }

  function runJob(view, call) {
    if (jobRunning) { return; }
    clearView(view);
    setJobRunning(true, view.panel);
    setJobStatus(view, TEXTS[view.running], "info");
    Promise.resolve().then(call).then(function (res) {
      showJobResult(view, res);
    }).catch(function () {
      setJobStatus(view, fmt(TEXTS.unknown_error, 0), "error");
    }).finally(function () {
      var keepFocus = focusIsFree(view);
      setJobRunning(false, view.panel);
      if (keepFocus) { $(view.button).focus(); }
    });
  }

  function startDryrun() {
    runJob(VIEWS.dryrun, function () { return api("POST", "/api/dryrun", {}, LIMITS.dryrun); });
  }

  /* Misma regla que el servidor (ui_jobs): AAAA-MM-DD estricto y una fecha real (el ano 0 no existe). */
  function validDate(value) {
    var m = /^([0-9]{4})-([0-9]{2})-([0-9]{2})$/.exec(value);
    if (m === null) { return false; }
    var y = parseInt(m[1], 10);
    var mo = parseInt(m[2], 10);
    var d = parseInt(m[3], 10);
    if (y < 1) { return false; }
    var dt = new Date(0);
    dt.setUTCFullYear(y, mo - 1, d);
    return dt.getUTCFullYear() === y && dt.getUTCMonth() === mo - 1 && dt.getUTCDate() === d;
  }

  /* Solo las claves cerradas del servidor; una vacia no se envia; con todo el historial no hay fechas. */
  function reportBody() {
    var body = {};
    body.kind = reportKind();
    body.lang = $("f-report-lang").value === "en" ? "en" : "es";
    if ($("f-report-all").checked) {
      body.all = true;
    } else {
      var since = $("f-report-since").value;
      var until = $("f-report-until").value;
      if (since !== "") { body.since = since; }
      if (until !== "") { body.until = until; }
    }
    return body;
  }

  function startReport() {
    if (jobRunning) { return; }
    var all = $("f-report-all").checked;
    var ids = ["f-report-since", "f-report-until"];
    ids.forEach(function (id) { $(id).removeAttribute("aria-invalid"); });
    if (!all) {
      for (var i = 0; i < ids.length; i += 1) {
        var value = $(ids[i]).value;
        if (value !== "" && !validDate(value)) {
          $(ids[i]).setAttribute("aria-invalid", "true");
          clearView(VIEWS.report);
          setJobStatus(VIEWS.report, ERRORS.bad_date, "error");
          $(ids[i]).focus();
          return;
        }
      }
      var sinceValue = $("f-report-since").value;
      var untilValue = $("f-report-until").value;
      if (sinceValue !== "" && untilValue !== "" && sinceValue > untilValue) {
        ids.forEach(function (id) { $(id).setAttribute("aria-invalid", "true"); });
        clearView(VIEWS.report);
        setJobStatus(VIEWS.report, ERRORS.bad_window, "error");
        $("f-report-since").focus();
        return;
      }
    }
    runJob(VIEWS.report, function () { return api("POST", "/api/report", reportBody(), LIMITS.report); });
  }

  function init() {
    translateStatic();
    readToken();
    $("btn-validate").addEventListener("click", validate);
    $("btn-save").addEventListener("click", requestSave);
    $("btn-reload").addEventListener("click", load);
    $("btn-confirm").addEventListener("click", function () { save(true); });
    $("btn-cancel").addEventListener("click", function () { hideConfirm(); $("btn-save").focus(); });
    $("btn-dryrun").addEventListener("click", startDryrun);
    $("btn-report").addEventListener("click", startReport);
    $("f-report-all").addEventListener("change", refreshJobs);
    $("f-report-kind").addEventListener("change", refreshJobs);
    buildReportForm();
    refreshButtons();
    if (token === "") { setStatus(TEXTS.no_token, "error"); return; }
    load();
  }

  init();
}());
