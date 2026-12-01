/* synclayer ui: pagina base y panel de configuracion (Fase 7, T8). Sin dependencias ni recursos externos.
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
    load_failed: "No se pudo cargar la configuraci\u00f3n."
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
    if (res.status === 0) { return TEXTS.network_error; }
    return errorText(errorCode(res), res.status);
  }
  function isOk(res) { return res.status === 200 && res.body !== null && res.body.ok === true; }

  /* El fragmento de la direccion trae el valor; se guarda solo en esta variable y se quita de la barra. */
  function readToken() {
    var m = /^#t=([A-Za-z0-9_-]+)$/.exec(location.hash);
    if (m) { token = m[1]; }
    if (location.hash !== "") { history.replaceState(null, "", location.pathname); }
  }

  /* Unica puerta de red: devuelve siempre {status, body}; status 0 = fallo de red; body null si no es un objeto JSON. */
  function api(method, path, body) {
    var opts = { method: method, headers: {}, cache: "no-store", credentials: "omit", redirect: "error" };
    opts.headers["X-SyncLayer-Token"] = token;
    if (method === "POST") {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body === undefined ? {} : body);
    }
    return fetch(path, opts).then(function (resp) {
      return resp.text().then(function (raw) {
        var parsed = null;
        try { parsed = JSON.parse(raw); } catch (e) { parsed = null; }
        if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) { parsed = null; }
        return { status: resp.status, body: parsed };
      }, function () {
        return { status: 0, body: null };
      });
    }, function () {
      return { status: 0, body: null };
    });
  }

  function setStatus(message, kind) {
    var el = $("status");
    el.textContent = message;
    el.className = "status " + kind;
  }

  function refreshButtons() {
    $("btn-validate").disabled = pending || !loaded;
    $("btn-save").disabled = pending || !loaded || blocked;
    $("btn-reload").disabled = pending;
    $("btn-confirm").disabled = pending;
    $("btn-cancel").disabled = pending;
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
      if (!isOk(st)) { loaded = false; blocked = false; refreshButtons(); setStatus(failureText(st), "error"); return; }
      state = st.body;
      showTarget(state.target !== null && typeof state.target === "object" ? state.target : {});
      buildForm(state);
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
    if (code === "config_not_file" || code === "config_link" || code === "config_unreadable") {
      blocked = true;
      hideConfirm();
      refreshButtons();
      setStatus(TEXTS.file_blocked + " " + failureText(res), "error");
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
    if (blocked) { setStatus(TEXTS.file_blocked, "error"); return; }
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
        setStatus(TEXTS.save_ok, "ok");
        return;
      }
      handleFailure(res);
    }).catch(onUnexpected);
  }

  function requestSave() {
    if (blocked) { setStatus(TEXTS.file_blocked, "error"); return; }
    if (fileStatus === "invalido") { clearProblems(); showConfirm(); return; }
    save(false);
  }

  function init() {
    translateStatic();
    readToken();
    $("btn-validate").addEventListener("click", validate);
    $("btn-save").addEventListener("click", requestSave);
    $("btn-reload").addEventListener("click", load);
    $("btn-confirm").addEventListener("click", function () { save(true); });
    $("btn-cancel").addEventListener("click", function () { hideConfirm(); $("btn-save").focus(); });
    refreshButtons();
    if (token === "") { setStatus(TEXTS.no_token, "error"); return; }
    load();
  }

  init();
}());
