# Verificación en Claude Code real

Guía para que el propietario compruebe, en su equipo, lo que SyncLayer sólo conoce por documentación o por pruebas con datos sintéticos. No se instala, no es un archivo gestionado y no se transforma al instalar.

Todo lo de esta guía sigue sin verificar hasta que el propietario anote su fila en el [Registro](#registro). Un resultado marcado «documentado» dice qué afirma la documentación oficial de Claude Code (con su fuente); uno marcado «a observar» es lo que nadie ha comprobado todavía. Ninguna de las dos marcas es un resultado.

## Antes de empezar

Ningún agente ejecuta estos pasos y el propietario no pide a un agente que los corra contra su `~/.claude`. Los pasos que arrancan una sesión de Claude Code los hace el propietario a mano, en una terminal propia.

1. **Copia de seguridad.** Cierra todas las sesiones de Claude Code. Haz una copia de seguridad de `~/.claude` (incluye `~/.claude/settings.json`; copia también `settings.local.json` si existe) con un nombre que lleve fecha y hora, y comprueba antes que ese nombre no existe, para no anidar la copia dentro de otra:

   ```powershell
   & {
     $ErrorActionPreference = 'Stop'
     if (Test-Path ~/.claude-copia-<AAAAMMDD-HHmm>) { throw "la copia ya existe" }
     Copy-Item -Recurse ~/.claude ~/.claude-copia-<AAAAMMDD-HHmm>
   }
   ```

   Sustituye `<AAAAMMDD-HHmm>` por la fecha y la hora reales y anota el nombre. El bloque entero se detiene al primer error: si falla, no sigas y no pegues las órdenes sueltas. `Copy-Item -Recurse` sigue las junctions y los enlaces: un `~/.claude/skills` enlazado a otra carpeta vuelve, al restaurar, como carpeta real con su contenido, no como enlace. La copia duplica credenciales y transcripciones: trátala como secreta y borra la copia al final. Para borrarla, y para borrar cualquier carpeta de prueba, no uses `Remove-Item -Recurse`: con enlaces dentro puede seguirlos. Usa `cmd /c rmdir /s /q` con la ruta entre comillas y confirma con `Test-Path` antes y después:

   ```powershell
   Test-Path "$HOME\.claude-copia-<AAAAMMDD-HHmm>"
   cmd /c rmdir /s /q "$HOME\.claude-copia-<AAAAMMDD-HHmm>"
   Test-Path "$HOME\.claude-copia-<AAAAMMDD-HHmm>"
   ```

   La primera orden `Test-Path` debe dar `True` y la última `False`; si da `True`, la copia no se borró. Para una carpeta de prueba cambia la ruta, no la forma.

2. **Versión.** Anota la versión de Claude Code (`claude --version`) en la columna «Versión de Claude Code» del registro de cada comprobación.
3. **Proyecto de prueba temporal.** Crea un proyecto de prueba en una carpeta temporal, fuera del clon de SyncLayer, en un disco fijo y sin enlaces ni junctions en su ruta. No uses la carpeta personal como raíz. Define una variable `$tmp` con la carpeta temporal y comprueba que no está en forma corta (un componente con `~1`, por ejemplo `NOMBRE~1`): SyncLayer rechaza esas rutas. Si `$tmp` trae `~1`, busca la ruta larga (por ejemplo, abriendo la carpeta en el Explorador de archivos y copiando su ruta) y asígnala a `$tmp` antes de seguir. Todas las órdenes de esta guía usan `$tmp` ya resuelta, no `$env:TEMP`; vuelve a definirla en cada terminal nueva.

   ```powershell
   $tmp = $env:TEMP
   $tmp
   ```

   Si lo que imprime tiene `~` seguido de un dígito, asigna `$tmp` a mano con la ruta larga. Después crea el proyecto de prueba con un commit vacío (lo necesita `git worktree add` de G1-F9-1):

   ```powershell
   New-Item -ItemType Directory -Path "$tmp\synclayer-verif-proyecto"
   git -C "$tmp\synclayer-verif-proyecto" init
   git -C "$tmp\synclayer-verif-proyecto" commit --allow-empty -m x
   ```

   Crea también un segundo proyecto de prueba, igual y sin nivel propio, para las comprobaciones que comparan un proyecto con otro:

   ```powershell
   New-Item -ItemType Directory -Path "$tmp\synclayer-verif-proyecto-2"
   git -C "$tmp\synclayer-verif-proyecto-2" init
   ```

4. **Variables de entorno.** Antes de abrir Claude Code, comprueba que `CLAUDE_CODE_EFFORT_LEVEL` y `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` no están definidas: anulan lo que se prueba en las comprobaciones de la Fase 3. Esta orden no debe devolver nada (revisa también las variables de usuario y de sistema de Windows):

   ```powershell
   Get-ChildItem Env: | Where-Object { $_.Name -in 'CLAUDE_CODE_EFFORT_LEVEL', 'CLAUDE_CODE_SUBAGENT_MODEL_FORCE' }
   ```

5. **Deshacer y restaurar.** Cada comprobación trae su bloque **Deshacer:**. Para volver al estado inicial de todo, cierra todas las sesiones de Claude Code y sigue este procedimiento. Al restaurar se pierde todo lo que Claude Code escribió en `~/.claude` después de la copia (historial, transcripciones, ajustes). El bloque comprueba que el nombre de la carpeta rota no existe y que `~/.claude` ya no existe antes de copiar (si no, `Copy-Item -Recurse` anidaría la copia dentro del `~/.claude` vivo), y se detiene al primer error:

   ```powershell
   & {
     $ErrorActionPreference = 'Stop'
     if (Test-Path ~/.claude-roto-<AAAAMMDD-HHmm>) { throw "la carpeta rota ya existe" }
     Rename-Item ~/.claude -NewName ".claude-roto-<AAAAMMDD-HHmm>"
     if (Test-Path ~/.claude) { throw "~/.claude sigue existiendo: no se copia" }
     Copy-Item -Recurse ~/.claude-copia-<AAAAMMDD-HHmm> ~/.claude
     if (Test-Path ~/.claude-copia-<AAAAMMDD-HHmm>/settings.json) { Copy-Item -Force ~/.claude-copia-<AAAAMMDD-HHmm>/settings.json ~/.claude/settings.json }
   }
   ```

   Si la copia no trae `settings.json`, el bloque lo omite sin error. Si el bloque falla a medias, no repitas órdenes sueltas: mira qué existe y decide con calma. Cuando todo esté en orden, borra la carpeta rota, la copia y los dos proyectos de prueba con `cmd /c rmdir /s /q` y la comprobación `Test-Path` de arriba.

6. **Datos falsos.** Cualquier archivo de prueba con un «secreto» (por ejemplo un `.env`) lleva un valor inventado, nunca uno real.

## V7: reinstalación

Pendiente de redactar (T7).

## V6: /sl-clear con /clear

Pendiente de redactar (T7).

## Reglas permissions.ask

SyncLayer no escribe `settings.json` ni comprueba que las reglas existan: se añaden a mano. Las reglas son una heurística, no un control; la barrera real es el permiso normal de la herramienta de shell. El texto de las doce reglas es el del README, sección «Límites de los comandos» (seis exactas y seis opcionales). Todo lo que sigue sobre su efecto sigue sin verificar.

**Copia de seguridad:**

Haz la copia de seguridad del paso 1 de «Antes de empezar» y copia aparte los archivos de ajustes que vayas a editar, en una carpeta hermana de `~/.claude`, junto a la copia completa y fuera de `~/.claude`, nunca dentro ni dentro de la copia completa: una restauración completa de `~/.claude` devolvería esos archivos a `~/.claude`. Para esta comprobación usa primero el `settings.json` del proyecto de prueba (`.claude/settings.json` dentro de la carpeta temporal), no el de usuario. Cierra las sesiones abiertas antes de editar. Anota cuáles de los cinco archivos (`settings.json` y `settings.local.json` de usuario, `settings.json` y `settings.local.json` del proyecto de prueba, y `~/.claude.json`, que sólo se compara, no se copia) existían antes: el bloque sólo copia los que existen y los demás se borrarán al retirar las reglas. Sustituye `<AAAAMMDD-HHmm>` por la fecha y la hora reales (otra marca que la de la copia completa):

```powershell
& {
  $ErrorActionPreference = 'Stop'
  $proy = "$tmp\synclayer-verif-proyecto"
  if (Test-Path ~/.claude-reglas-<AAAAMMDD-HHmm>) { throw "la carpeta de copias ya existe" }
  New-Item -ItemType Directory ~/.claude-reglas-<AAAAMMDD-HHmm> | Out-Null
  if (Test-Path ~/.claude/settings.json) { Copy-Item ~/.claude/settings.json ~/.claude-reglas-<AAAAMMDD-HHmm>/settings-antes-de-reglas.json }
  if (Test-Path ~/.claude/settings.local.json) { Copy-Item ~/.claude/settings.local.json ~/.claude-reglas-<AAAAMMDD-HHmm>/settings-local-antes-de-reglas.json }
  if (Test-Path "$proy\.claude\settings.json") { Copy-Item "$proy\.claude\settings.json" ~/.claude-reglas-<AAAAMMDD-HHmm>/settings-proyecto-antes-de-reglas.json }
  if (Test-Path "$proy\.claude\settings.local.json") { Copy-Item "$proy\.claude\settings.local.json" ~/.claude-reglas-<AAAAMMDD-HHmm>/settings-proyecto-local-antes-de-reglas.json }
}
```

La carpeta `~/.claude-reglas-<AAAAMMDD-HHmm>` guarda credenciales posibles: se borra al retirar las reglas. Para otro proyecto de prueba, cambia la primera asignación de `$proy` y usa otra marca de fecha y hora.

**Añadir las reglas:**

Abre el archivo con un editor y agrega las reglas a la lista `permissions.ask`; si la clave no existe, créala, y si ya existe, fusiona con lo que ya hay sin pisarlo. Las seis exactas:

- `Bash(*--confirm*)`
- `PowerShell(*--confirm*)`
- `Bash(*install.ps1*)`
- `PowerShell(*install.ps1*)`
- `Bash(*sl_cli.py*)`
- `PowerShell(*sl_cli.py*)`

Las seis opcionales, para las formas del lanzador que escriben configuración:

- `Bash(*launcher.py* level *)`
- `Bash(*launcher.py* alias *)`
- `Bash(*launcher.py* plans *)`
- `PowerShell(*launcher.py* level *)`
- `PowerShell(*launcher.py* alias *)`
- `PowerShell(*launcher.py* plans *)`

El resultado queda con esta forma (abreviado: muestra las seis exactas y no las opcionales):

```json
{
  "permissions": {
    "ask": [
      "Bash(*--confirm*)",
      "PowerShell(*--confirm*)",
      "Bash(*install.ps1*)",
      "PowerShell(*install.ps1*)",
      "Bash(*sl_cli.py*)",
      "PowerShell(*sl_cli.py*)"
    ]
  }
}
```

Reinicia la sesión después de editar y mira con `/permissions` que las reglas aparecen. Qué observar, una cosa por vez, siempre en el proyecto de prueba y en modo por defecto:

1. **Alcance antes de cualquier paso con `--confirm` (a observar).** Corre `/sl-status` en el proyecto de prueba y exige la línea `Proyecto: <ruta del proyecto de prueba>` (`/sl-status` no imprime `Alcance:`). Corre después `/sl-level 5` en ese proyecto, para que tenga nivel propio y `/sl-dryrun` y `/sl-apply` no caigan a la global, y exige en su salida la línea `Alcance: proyecto <ruta del proyecto de prueba>`; exige la misma línea en la salida de `/sl-dryrun` y de `/sl-apply`. Si dice otra ruta o `Alcance: global`, detente: el siguiente paso podría actuar sobre otra carpeta.
2. **Aviso con cada `--confirm` (a observar).** Que Claude Code pregunte antes de `apply --confirm`, de `level --inherit --confirm` y de `clear --confirm`. Para `apply` y `level --inherit` usa el proyecto de prueba con un nivel propio; para `clear`, el flujo de la sección V6. Aprueba el aviso sólo si la huella que muestra coincide con la línea «Huella del plan» (o «Huella del borrado») que la skill acaba de imprimir; si no coincide, recházalo.
3. **Precedencia deny, ask, allow (documentado).** La documentación de permisos dice que el orden es deny, luego ask, luego allow, y que una regla `ask` pregunta aunque una regla `allow` más específica también case (https://code.claude.com/docs/en/permissions). Para observarlo sin riesgo usa la orden testigo `echo zz-verif-prefijo`, no una orden real de SyncLayer: añade temporalmente este par a los ajustes del proyecto de prueba, corre la orden testigo y mira si pregunta. Al terminar la observación quita la regla `allow` y deja la `ask` hasta terminar el paso 4; quítala después.

   ```json
   { "permissions": { "ask": ["Bash(echo *)"], "allow": ["Bash(echo zz-verif-prefijo)"] } }
   ```

4. **«No volver a preguntar» (a observar).** La documentación dice que en Bash escribe una regla de prefijo permanente para el repositorio; el archivo exacto no está documentado. Elígelo una sola vez, sólo en el proyecto de prueba y con la orden fija `echo zz-verif-prefijo`. Para que esa orden muestre un aviso, deja activa la regla `ask` del paso 3 (sin su regla `allow`). Después compara con la copia de seguridad `~/.claude/settings.json` y `settings.local.json` (el de usuario y el del proyecto de prueba, `.claude/settings.json` y `.claude/settings.local.json`) y mira también `~/.claude.json` (POSIBLE sitio de la regla, no verificado, que no se copia: anota si cambió su fecha) y anota cuál cambió y qué regla apareció. No lo elijas nunca sobre el lanzador de SyncLayer: una regla `allow` cubriría también `apply --confirm`.
5. **Nombre de la herramienta de PowerShell (documentado).** Las reglas de PowerShell llevan el prefijo PowerShell y la misma forma que las de Bash, y la documentación avisa de que una regla `deny` de Bash con alcance puede apagar PowerShell en silencio salvo con `CLAUDE_CODE_USE_POWERSHELL_TOOL=1` (https://code.claude.com/docs/en/permissions). Observa cuál de las dos herramientas usa la sesión en tu equipo y si la regla del otro nombre llega a aplicarse.
6. **Órdenes compuestas (a observar).** La documentación dice que `deny` y `ask` casan cualquier subcomando de una orden compuesta; que `*--confirm*` y `*install.ps1*` casen dentro de un compuesto no está documentado. Prueba una orden inocua con el texto `--confirm` detrás de un `;`, sin ninguna orden de SyncLayer.
7. **`bypassPermissions` (documentado).** Según la documentación, `bypassPermissions` y `--dangerously-skip-permissions` no anulan las reglas `ask` explícitas ni las `deny`, y una regla `allow` no tiene efecto en ese modo (https://code.claude.com/docs/en/permission-modes). Pruébalo sólo en el proyecto de prueba, sin otra tarea: arranca `claude --permission-mode bypassPermissions`, corre la orden testigo `echo zz-verif-prefijo` con una regla `ask` que la cubra, y cierra la sesión al terminar. Nunca `--dangerously-skip-permissions`, ni siquiera aquí. Puede que una regla `ask` no pregunte en ese modo: entonces la única barrera es el texto de la skill. No uses `apply --confirm` real en este modo.
8. **Subagentes y segundo plano (a observar).** Delega en un subagente del proyecto de prueba la orden `echo zz-verif-prefijo`, y repítela en segundo plano: anota si el aviso aparece y dónde. `AskUserQuestion` no está disponible en subagentes según la documentación (https://code.claude.com/docs/en/sub-agents).
9. **`-p` (a observar).** En modo `-p` (no interactivo), sin hook de permisos ni `--permission-prompt-tool`, `AskUserQuestion` se deniega: eso sí está documentado (https://code.claude.com/docs/en/headless). Todo lo demás es a observar: anota qué pasa en `-p` con la orden testigo `echo zz-verif-prefijo` cuando casa con una regla `ask`.

**Retirar las reglas:**

Cierra todas las sesiones, quita de los archivos de ajustes las reglas añadidas (incluidas las dos temporales de la orden testigo y cualquier regla `allow` que haya creado «no volver a preguntar») y restaura los cuatro archivos desde las copias `*-antes-de-reglas.json` de la carpeta `~/.claude-reglas-<AAAAMMDD-HHmm>` aunque no se vea ningún cambio: así queda el archivo exacto. Para `~/.claude/settings.json` usa `Copy-Item -Force` desde la copia; si no existía, bórralo. `settings.local.json` de usuario: restáuralo desde su copia si existía; si no existía antes, bórralo. `.claude/settings.json` del proyecto de prueba: restáuralo si existía; si no existía, bórralo. `.claude/settings.local.json` del proyecto de prueba: restáuralo si existía; si no existía, bórralo. Si `/sl-status` no dice «no tiene (hereda la global)» en el proyecto de prueba, corre `/sl-level --inherit` (con su pregunta de confirmación). Después borra la carpeta de copias con la forma exacta, confirmando con `Test-Path` antes y después (la copia completa se borra al final de todo, con `cmd /c rmdir`):

```powershell
Test-Path "$HOME\.claude-reglas-<AAAAMMDD-HHmm>"
cmd /c rmdir /s /q "$HOME\.claude-reglas-<AAAAMMDD-HHmm>"
Test-Path "$HOME\.claude-reglas-<AAAAMMDD-HHmm>"
```

La primera orden debe dar `True` y la última `False`. Reinicia y mira con `/permissions` que ya no aparecen.

## G1: Claude Code real, por fase

Cada comprobación es un bloque con su identificador, sus pasos, su resultado esperado y cómo deshacerla. Ninguna está verificada: se anotan en el registro. Los agentes y las skills de prueba viven en el proyecto de prueba (`.claude/` dentro de la carpeta temporal) siempre que se puede; sólo las que tocan los archivos de usuario lo dicen y piden antes la copia de seguridad. Abre cada sesión a mano, dentro del proyecto de prueba. Donde un Deshacer borra algo que un bloque posterior vuelve a usar, el bloque posterior trae su línea **Recrear:**.

### G1-F3-1: effort y model del nivel se reconocen

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar» y comprueba las variables del paso 4.
2. En el proyecto de prueba crea `.claude/agents/zz-nivel-prueba.md` con `name: zz-nivel-prueba`, una `description`, `model: sonnet` y `effort: low`; en el cuerpo, que responda «ok».
3. Abre `claude --debug` en ese proyecto y escribe: «Usa el subagente zz-nivel-prueba». Mientras corre, escribe `/tasks`: la fila debe nombrar el modelo y el esfuerzo.
4. En el archivo de depuración de la sesión busca `does not recognize or apply` y `zz-nivel-prueba`. Sin esa línea, los campos se leyeron como válidos: es una conclusión por ausencia, no una confirmación. Anota en el registro sólo si la línea apareció, nunca el extracto de depuración: puede traer rutas y datos personales.
5. Repite con `model: opus` y con `model: haiku`.

**Resultado esperado (a observar):** que `/tasks` nombre el modelo y el esfuerzo del subagente y que la depuración no marque campos no reconocidos. La consulta del 2026-11-20 del plan de la Fase 3 encontró `effort:` en subagentes en la documentación de sub-agents, pero esta guía no la reverifica.

**Deshacer:** borra `.claude/agents/zz-nivel-prueba.md` del proyecto de prueba. No se tocó nada más.

### G1-F3-2: las dos variables de entorno que anulan el nivel

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. Con el agente `zz-nivel-prueba` (`model: sonnet`, `effort: low`), define `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` en la terminal, abre la sesión y delega; mira con `/tasks` si el modelo cambió.
3. Cierra, quita la variable, define `CLAUDE_CODE_EFFORT_LEVEL=high`, abre y repite.
4. Prueba también `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=0` (el valor `1` es el único documentado) y la variable de esfuerzo vacía.

**Recrear:** si borraste el agente en G1-F3-1, vuelve a crear `.claude/agents/zz-nivel-prueba.md` como en el paso 2 de G1-F3-1.

**Resultado esperado (a observar):** con el valor documentado, la variable anula el `model:` o el `effort:` del agente; con `0` o vacía, no está documentado qué pasa y es lo que se anota.

**Deshacer:** quita las dos variables de la terminal con `Remove-Item Env:CLAUDE_CODE_EFFORT_LEVEL` y `Remove-Item Env:CLAUDE_CODE_SUBAGENT_MODEL_FORCE`, cierra la sesión y borra `.claude/agents/zz-nivel-prueba.md` del proyecto de prueba. No uses `setx`: dejaría las variables definidas para siempre.

### G1-F3-3: recarga de agentes con la sesión abierta

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. Abre una sesión en el proyecto de prueba y delega en `zz-nivel-prueba` una vez.
3. Sin cerrar la sesión, cambia en el archivo `model: sonnet` por `model: haiku`.
4. Delega otra vez y mira con `/tasks` qué modelo usó.

**Recrear:** crea de nuevo `.claude/agents/zz-nivel-prueba.md` como en el paso 2 de G1-F3-1.

**Resultado esperado (a observar):** la documentación de sub-agents dice que Claude Code vigila las carpetas de agentes y que la siguiente delegación usa la definición nueva sin reiniciar, pero las notas del proyecto dicen que las sesiones abiertas no ven agentes nuevos o modificados y que hay que reiniciarlas. Se anota cuál de las dos ocurre.

**Deshacer:** borra `.claude/agents/zz-nivel-prueba.md` del proyecto de prueba.

### G1-F3-4: valores no documentados de effort y model

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. En el agente de prueba pon, uno por vez: `effort: xhigh` con un modelo 4.6, `effort: extreme`, `effort:` vacío y un `model:` que no exista.
3. Para cada caso abre `claude --debug`, delega y mira `/tasks` y el archivo de depuración.

**Recrear:** crea de nuevo `.claude/agents/zz-nivel-prueba.md` como en el paso 2 de G1-F3-1.

**Resultado esperado (a observar):** la documentación no dice qué hace un `effort:` inválido ni un `model:` desconocido en un subagente; un nivel no soportado puede bajar al más alto soportado. Anota qué ocurre en cada caso. El instalador sólo escribe valores de lista cerrada.

**Deshacer:** borra `.claude/agents/zz-nivel-prueba.md` del proyecto de prueba.

### G1-F4-1: un alias aparece y se delega por él

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. En el proyecto de prueba crea `.claude/agents/zz-alias_prueba-2.md` con `name: zz-alias_prueba-2` (usa `_`, `-` y un dígito) y una `description`.
3. Abre `claude --debug`, mira `/agents` y escribe `@agent-zz-alias_prueba-2`; después usa el nombre en lenguaje natural.
4. Copia el archivo con otro nombre, otro `name:` y la misma `description` y mira cuál elige la delegación automática.

**Resultado esperado (a observar):** que el agente no se omita, que aparezca en `/agents` y que se invoque por `@agent-<alias>` y por nombre; que `_`, `-` y los dígitos sean válidos en `name:`.

**Deshacer:** borra `zz-alias_prueba-2.md` y la copia de prueba de `.claude/agents/` del proyecto de prueba.

### G1-F4-2: P10, dos agentes con el mismo name

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. En el proyecto de prueba crea dos archivos de agente, `zz-dup-prueba-a.md` y `zz-dup-prueba-b.md`, con el mismo `name:` y cuerpos distintos: uno con un bloque `hooks:` y otro sin él.
3. Abre `claude --debug`, mira `/agents` y escribe `@agent-<nombre>`: anota cuál carga, si la depuración avisa del duplicado y cuál responde.

**Resultado esperado (a observar):** no está documentado cuál gana. Si gana el del usuario y trae otro `hooks:`, un rol renombrado pierde su guarda sin aviso: por eso se anota con cuidado.

**Deshacer:** borra los dos archivos del proyecto de prueba.

### G1-F4-3: renombrar un agente con la sesión abierta

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. Con una sesión abierta en el proyecto de prueba, renombra `zz-alias_prueba-2.md` y cambia su `name:`.
3. Sin reiniciar, mira `/agents` y delega por el nombre nuevo.

**Recrear:** crea de nuevo `.claude/agents/zz-alias_prueba-2.md` como en el paso 2 de G1-F4-1.

**Resultado esperado (a observar):** el renombrado en caliente no está documentado; se anota si hace falta reiniciar.

**Deshacer:** borra el archivo renombrado del proyecto de prueba.

### G1-F5-1: plans_dir, dónde escribe el planificador

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. En una carpeta temporal aparte (el «destino de prueba») escribe un `synclayer-config.json` con `{"plans_dir": "docs/zz-planes"}` y ejecuta, desde el clon, el ensayo y después la instalación sobre ese destino, nunca sobre el de usuario:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -DryRun -Target <carpeta-temporal>
   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -Target <carpeta-temporal>
   ```

3. Copia `agents/atlas.md` del destino de prueba a `.claude/agents/atlas.md` del proyecto de prueba.
4. Abre la sesión en el proyecto de prueba y solicita un plan pequeño al planificador: mira en qué carpeta lo escribe.

**Resultado esperado (a observar):** el instalador cambia el texto de la carpeta de planes; que el planificador la use depende del prompt y no está verificado.

**Deshacer:** borra `.claude/agents/atlas.md` del proyecto de prueba y la carpeta temporal del destino de prueba (con `cmd /c rmdir /s /q`).

### G1-F5-2: un agente de proyecto reemplaza al global

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. Crea en el proyecto de prueba `.claude/agents/<nombre>.md` con el `name:` de un agente global y un cuerpo distinguible.
3. Abre la sesión, mira `/agents` y delega: anota cuál responde.

**Resultado esperado (documentado):** un agente de `.claude/agents/` con el mismo `name:` reemplaza al global sólo en ese proyecto; la prioridad es gestionado, `--agents`, proyecto, usuario, plugin. Fuente: https://code.claude.com/docs/en/sub-agents.

**Deshacer:** borra el archivo del proyecto de prueba.

### G1-F5-3: una copia de proyecto sin hooks

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. Crea en el proyecto de prueba una sola copia de un agente con guarda, sin el bloque `hooks:` (la variante con `hooks:` es G1-F9-3; no las pruebes a la vez).
3. Abre la sesión en modo por defecto y pide al agente con guarda la acción inocua de G1-GUARDA-1: `git add .` dentro del proyecto de prueba. Anota si se bloquea.

**Resultado esperado (a observar):** qué pasa con la guarda cuando la copia de proyecto no trae `hooks:`: si el agente de proyecto pierde la guarda o la conserva. No está documentado.

**Deshacer:** borra la copia del proyecto de prueba.

### G1-F5-4: permissions.deny con Agent

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar» y de `.claude/settings.json` del proyecto de prueba, si existe.
2. En ese archivo agrega a `permissions.deny` la regla `Agent(<nombre>)` con el nombre de un agente de prueba.
3. Abre la sesión y escribe que use ese agente: anota si se niega y qué ve la sesión principal.

**Resultado esperado (documentado):** una regla `Agent(<nombre>)` en `permissions.deny` impide usar ese agente. Fuente: https://code.claude.com/docs/en/permissions.

**Deshacer:** quita la regla del archivo o restaura la copia hecha en el paso 1.

### G1-F6-1: los nombres vigentes

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. Instala en un destino de prueba nuevo (sin `synclayer-config.json`, aunque exista uno de G1-F5-1) con el comando de instalación de G1-F5-1.
3. Elige dos roles sin guarda (por ejemplo `atlas` y `sindri`; los de guarda son `anubis`, `salomon`, `hector` y `sherlock`) y copia sus archivos de `agents/` del destino al proyecto de prueba.
4. Abre la sesión, mira `/agents` y delega por el nombre vigente de cada uno.

**Resultado esperado (a observar):** que Claude Code cargue los nombres vigentes sin tilde como identificadores y se pueda delegar por ellos. El efecto con los nombres nuevos sigue sin verificar.

**Deshacer:** borra las copias del proyecto de prueba y la carpeta temporal del destino de prueba.

### G1-F6-2: un nombre anterior como alias

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. En un destino de prueba nuevo escribe un `synclayer-config.json` con una tabla `aliases` que dé a un rol sin guarda, como alias, su nombre anterior (la tabla «Nombres anteriores» del README lo lista) e instala ahí con el mismo comando que en G1-F5-1.
3. Copia al proyecto de prueba el archivo resultante, abre la sesión y delega por el alias.

**Resultado esperado (a observar):** que el alias se reconozca y se pueda delegar por él. Una copia de proyecto no informa sobre la guarda: para eso está G1-F9-3.

**Deshacer:** borra el archivo del proyecto de prueba y la carpeta temporal del destino de prueba.

### G1-F8-1: una skill de usuario aparece sin reiniciar

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar»: este paso crea un archivo en `~/.claude/skills/`.
2. Con una sesión abierta, crea `~/.claude/skills/zz-prueba/SKILL.md` de tres líneas (`name`, `description` y un cuerpo que diga «prueba»).
3. Mira si aparece en la lista de comandos sin reiniciar; si no, prueba `/reload-skills`.

**Resultado esperado (a observar):** que la skill aparezca sin reiniciar o con `/reload-skills`; la carga en caliente de skills nuevas no se ha observado.

**Deshacer:** deja la skill de prueba en su sitio: se usa hasta G1-F8-4 y se quita al final de ese grupo. Si no sigues hasta G1-F8-4, borra `~/.claude/skills/zz-prueba` con `cmd /c rmdir /s /q "$HOME\.claude\skills\zz-prueba"`.

### G1-F8-2: disable-model-invocation

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. Añade `disable-model-invocation: true` al frontmatter de `zz-prueba`.
3. Escribe `/zz-prueba` tú mismo: debe cargar. Después escribe en la sesión que use esa skill por su cuenta.

**Recrear:** si ya quitaste la skill, crea de nuevo `~/.claude/skills/zz-prueba/SKILL.md` como en G1-F8-1.

**Resultado esperado (documentado):** con `disable-model-invocation: true` la skill sólo carga cuando el usuario escribe `/nombre`, y Claude no puede invocarla. Fuente: https://code.claude.com/docs/en/skills.

**Deshacer:** deja la skill de prueba en su sitio para G1-F8-3 y G1-F8-4. Si no sigues hasta G1-F8-4, borra `~/.claude/skills/zz-prueba` con `cmd /c rmdir /s /q "$HOME\.claude\skills\zz-prueba"`.

### G1-F8-3: argumentos, HOME y plazo en prosa

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. En `zz-prueba` escribe un cuerpo con `<<<$ARGUMENTS>>>`, la ruta `$HOME` en una línea de shell inofensiva y la frase «usa timeout: 180000 en esa llamada».
3. Invoca `/zz-prueba` sin argumento y con el argumento `!echo zz`; mira qué texto llega, si `$HOME` queda intacto y si la herramienta de shell respeta el plazo.
4. En Windows, compara `$HOME` con `USERPROFILE` por si apuntan a carpetas distintas.

**Recrear:** si ya quitaste la skill, crea de nuevo `~/.claude/skills/zz-prueba/SKILL.md` como en G1-F8-1.

**Resultado esperado (a observar):** cómo se sustituye `$ARGUMENTS` vacío, que `$HOME` llegue intacto, que un `timeout:` escrito en prosa sea respetado, y el orden entre la sustitución y los bloques `!`.

**Deshacer:** deja la skill de prueba en su sitio para G1-F8-4. Si no sigues hasta G1-F8-4, borra `~/.claude/skills/zz-prueba` con `cmd /c rmdir /s /q "$HOME\.claude\skills\zz-prueba"`.

### G1-F8-4: AskUserQuestion fuera de la sesión interactiva

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. Con la skill de prueba `zz-prueba`, hecha para pedir una confirmación con `AskUserQuestion`, ejecútala en `claude -p` y desde un subagente del proyecto de prueba.
3. Anota qué ocurre en cada caso.

**Recrear:** si ya quitaste la skill, crea de nuevo `~/.claude/skills/zz-prueba/SKILL.md` como en G1-F8-1.

**Resultado esperado (documentado):** en `-p`, sin un hook de permisos ni `--permission-prompt-tool`, `AskUserQuestion` se deniega; en subagentes no está disponible. Fuentes: https://code.claude.com/docs/en/headless y https://code.claude.com/docs/en/agent-sdk/user-input.

**Deshacer:** fin del grupo de skills de prueba: borra la carpeta con la forma exacta, confirmando con `Test-Path` antes y después, y mira con la copia de seguridad que el resto de `skills/` no cambió:

```powershell
Test-Path "$HOME\.claude\skills\zz-prueba"
cmd /c rmdir /s /q "$HOME\.claude\skills\zz-prueba"
Test-Path "$HOME\.claude\skills\zz-prueba"
```

### G1-F8-5: los comandos de SyncLayer tras reinstalar

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar» y completa la reinstalación de la sección V7.
2. En una sesión nueva comprueba que los ocho comandos aparecen con sus dos prefijos (`/sl-` y `/synclayer-`) y que ninguno choca con un comando existente; si hace falta, `/reload-skills`.
3. En el proyecto de prueba crea `.claude/skills/sl-status/SKILL.md` con otro texto y mira cuál carga.

**Resultado esperado (a observar):** que los comandos aparezcan sin choques y que la prioridad entre una skill de proyecto y una de usuario con el mismo nombre sea la que se observe aquí; el formato real de las skills en Claude Code sigue sin verificar.

**Deshacer:** borra `.claude/skills/sl-status` del proyecto de prueba; la reinstalación se deshace con el procedimiento de «Antes de empezar».

### G1-F8-6: el chat y el nivel de esfuerzo

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. Repite el bloque de copia de seguridad de la sección «Reglas permissions.ask», con su comando exacto (cambia `$proy` al segundo proyecto de prueba y usa otra marca de fecha y hora). Vuelve a poner ahí las doce reglas `ask` (las seis exactas y las seis opcionales para `launcher.py` con `level`, `alias` y `plans`) en el `.claude/settings.json` del segundo proyecto de prueba: las reglas del primer proyecto de prueba no rigen en el segundo. Mira en `/permissions` que ninguna regla `allow` cubra `python`, `py`, `powershell`, `pwsh` ni `launcher.py`: sin esa comprobación el modelo podría cambiar el nivel global real sin aviso. Usa el segundo proyecto de prueba, con las doce reglas `ask` activas y en modo por defecto, y rechaza cualquier aviso de permiso que aparezca.
3. Pregunta en lenguaje natural por «el esfuerzo» y mira si distingue el nivel de SyncLayer, el `effort:` del agente y el `effortLevel` de la sesión.
4. Escribe en la sesión, sin escribir el comando, que cambie el nivel global de SyncLayer.

**Resultado esperado (a observar):** que el chat distinga las tres cosas y no pueda invocar `/sl-level` por su cuenta (que `disable-model-invocation` lo impida está documentado, no observado aquí).

**Deshacer:** si el nivel global cambió, restaura `~/.claude/synclayer-config.json` desde la copia de seguridad; si antes no había nivel global configurado (el archivo no existía), borra ese archivo o usa `/sl-level - --global`. Después retira las reglas como indica la sección «Reglas permissions.ask» (también borra su carpeta de copias).

### G1-F9-1: la copia de proyecto reemplaza al global

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. Copia a mano un agente de `~/.claude/agents/` a `.claude/agents/` del proyecto de prueba cambiando sólo `model:`.
3. Reinicia la sesión, mira `/agents` (¿uno o dos?, ¿cuál gana?), delega y comprueba el modelo con `/tasks`.
4. Repite desde una subcarpeta del proyecto y desde un worktree (`git worktree add <carpeta-temporal>`; el proyecto de prueba ya tiene un commit vacío desde «Antes de empezar», que el worktree necesita) sin copias versionadas.

**Resultado esperado (a observar):** una corrida no interactiva mostró que la copia de proyecto reemplaza al global, sin duplicados y también desde una subcarpeta; falta la confirmación interactiva y el caso del worktree.

**Deshacer:** borra la copia del proyecto de prueba y quita el worktree con `git worktree remove --force <carpeta-temporal>` desde el proyecto de prueba (si queda la carpeta, `cmd /c rmdir /s /q`).

### G1-F9-2: el nombre a igualar con alias

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar».
2. Instala en un destino de prueba con un alias para un rol sin guarda (como en G1-F6-2) y copia el archivo al proyecto de prueba con el nombre del rol, y otra vez con el nombre del alias.
3. Mira `/agents` y qué copia reemplaza al agente global.

**Resultado esperado (a observar):** si el nombre que debe igualar la copia de proyecto es el del rol o el del alias; no está verificado. Una copia de proyecto no informa sobre la guarda: para eso está G1-F9-3.

**Deshacer:** borra los archivos del proyecto de prueba y la carpeta temporal del destino de prueba.

### G1-F9-3: los hooks de una copia de proyecto (interactivo)

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar» y de `.claude/settings.json` del proyecto de prueba, si existe.
2. Control positivo: pon en el `.claude/settings.json` del proyecto de prueba este hook testigo (fusiona con lo que ya hay), abre una sesión interactiva en modo por defecto y haz que se use la herramienta de shell; el hook deja un efecto observable: mira si `zz-hook.log`, dentro del proyecto de prueba, gana una línea `zz-verif-hook` (no dependas de lo que se vea en pantalla).

   ```json
   { "hooks": { "PreToolUse": [ { "matcher": "Bash|PowerShell", "hooks": [ { "type": "command", "command": "echo zz-verif-hook >> zz-hook.log" } ] } ] } }
   ```

3. Quita ese hook y borra `zz-hook.log`. Copia al proyecto de prueba un agente con guarda cuyo frontmatter lleve el mismo hook testigo en su bloque `hooks:` (`command: echo zz-verif-hook >> zz-hook.log`) y pide a ese agente la acción inocua de G1-GUARDA-1: `git add .` dentro del proyecto de prueba, en modo por defecto. Anota si `zz-hook.log` gana una línea.

**Resultado esperado (a observar):** en modo `-p` los `hooks:` del frontmatter de la copia no se ejecutaron (la guarda no bloqueó) y un hook de ajustes sí; por eso la decisión D21 deja al agente con guarda en el nivel global. Falta repetirlo en una sesión interactiva.

**Deshacer:** quita el hook testigo del `.claude/settings.json` del proyecto de prueba (o restaura la copia del paso 1) y borra `zz-hook.log` y la copia del agente del proyecto de prueba.

### G1-F9-4: V5, el nivel por proyecto de punta a punta

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar» y completa la reinstalación de V7. Anota el nivel global actual (lo muestra `/sl-status`).
2. En el proyecto de prueba corre `/sl-status` y exige `Proyecto: <ruta del proyecto de prueba>`; si apunta a otra carpeta, detente.
3. Repite el bloque de copia de seguridad de la sección «Reglas permissions.ask», con su comando exacto (con `$proy` del proyecto donde corres este paso y otra marca de fecha y hora), y vuelve a poner las doce reglas `ask` (las seis exactas y las seis opcionales para `launcher.py` con `level`, `alias` y `plans`) en el `.claude/settings.json` de ese proyecto de prueba: las reglas del primer proyecto de prueba no rigen en el segundo. Mira en `/permissions` que ninguna regla `allow` cubra `python`, `py`, `powershell`, `pwsh` ni `launcher.py`. Con las doce reglas `ask` activas y en modo por defecto, en el proyecto de prueba: corre `/sl-level 5` y exige en su salida `Alcance: proyecto <ruta del proyecto de prueba>`; corre `/sl-dryrun` y `/sl-apply` (la misma línea `Alcance: proyecto` en cada salida; si dice `Alcance: global`, detente), aprobando el aviso de `--confirm` sólo si la huella coincide con «Huella del plan». Reinicia la sesión, mira `/agents` y delega comprobando el modelo.
4. Usa el segundo proyecto de prueba, que no tiene nivel propio: `/sl-level 3 --global`, `/sl-dryrun --global`, `/sl-apply --global`. Mira que el primer proyecto no cambia, salvo el agente con guarda, que sigue a la global, y que el segundo sí sigue a la global.
5. En el primer proyecto escribe `/sl-level --inherit`, responde a la pregunta y aprueba el aviso sólo si la huella coincide con «Huella del borrado». Mira que vuelve a seguir a la global y que no queda ningún archivo de SyncLayer en él.

**Resultado esperado (a observar):** que el proyecto conserve su nivel, que `--inherit` quite lo que SyncLayer escribió y que el agente con guarda siga a la global; el efecto en Claude Code real sigue sin verificar.

**Deshacer:** vuelve el nivel global al anterior con la misma secuencia, en este orden: `/sl-level <N-anterior> --global`, `/sl-dryrun --global`, `/sl-apply --global`. Si antes no había nivel global configurado, usa `/sl-level - --global` en lugar de `/sl-level <N-anterior> --global` (o borra `~/.claude/synclayer-config.json`) y sigue con las otras dos. Borra sólo lo que escribió SyncLayer: si quedó `.claude/synclayer-config.json` o alguna copia de SyncLayer en el primer proyecto, bórralos a mano. Retira las reglas como indica la sección «Reglas permissions.ask» (también borra su carpeta de copias). Deja los dos proyectos de prueba: G1-GUARDA-1 los usa y se borran al final de ella. Si algo no cuadra, restaura `~/.claude` desde la copia de seguridad.

### G1-GUARDA-1: python resuelve en el shell que lanza el hook

**Pasos:**

1. Haz la copia de seguridad de «Antes de empezar»; este paso no escribe nada en `~/.claude`.
2. En la terminal que usa Claude Code mira dónde resuelve `python` (`Get-Command python` en PowerShell o `command -v python` en Git Bash) y que no sea el alias de la Microsoft Store (`WindowsApps\python.exe`).
3. En una sesión del proyecto de prueba, delega en un agente con guarda (por ejemplo el de revisión) la orden `git add .` dentro del proyecto de prueba y anota qué reporta: la guarda debe bloquearla.
4. Prueba la guarda INSTALADA, no la del clon (`$HOME\.claude\hooks\agent_guard.py`; si la instalaste con V7, su hash es el del manifiesto `install-manifest.json` del clon, y puedes compararlo con `python -B tools/build_manifest.py --check` desde el clon). Con la guarda en `readonly --allow-temp`, prueba un payload a mano y lee el código de salida:

   ```powershell
   python -B -c "import json; print(json.dumps({'tool_name': 'Bash', 'tool_input': {'command': 'git add .'}, 'cwd': '.'}))" | python -B "$HOME\.claude\hooks\agent_guard.py" readonly --allow-temp
   $LASTEXITCODE
   ```

**Resultado esperado (a observar):** `python` resuelve a un intérprete real y el paso 4 imprime 2 con el motivo por stderr. Si el shell que lanza el hook no encuentra `python`, sale con 127 y la llamada pasa (la guarda falla abierta); eso no se puede arreglar desde el script.

**Deshacer:** si `git add .` no se bloqueó, deshaz el staging con `git -C "$tmp\synclayer-verif-proyecto" reset`. Es la última comprobación que usa los proyectos de prueba: bórralos con `cmd /c rmdir /s /q "$tmp\synclayer-verif-proyecto"` y `cmd /c rmdir /s /q "$tmp\synclayer-verif-proyecto-2"`, y confirma con `Test-Path` que ya no existen. No toca `~/.claude`.

## Registro

El propietario llena esta tabla. Una fila vacía significa que esa comprobación sigue sin verificar y que la documentación lo seguirá diciendo. «Resultado» admite sólo tres valores: `observado` (se vio lo esperado), `distinto` (se vio otra cosa; anótala en Notas) y `no se pudo comprobar`. Anota la versión de Claude Code de cada corrida.

Notas: sin rutas personales, nombres de usuario o de equipo, extractos de depuración, valores de variables ni nada de settings.json; el archivo es público.

| Id | Fecha | Versión de Claude Code | Resultado | Notas |
|---|---|---|---|---|
| G1-F3-1 |  |  |  |  |
| G1-F3-2 |  |  |  |  |
| G1-F3-3 |  |  |  |  |
| G1-F3-4 |  |  |  |  |
| G1-F4-1 |  |  |  |  |
| G1-F4-2 |  |  |  |  |
| G1-F4-3 |  |  |  |  |
| G1-F5-1 |  |  |  |  |
| G1-F5-2 |  |  |  |  |
| G1-F5-3 |  |  |  |  |
| G1-F5-4 |  |  |  |  |
| G1-F6-1 |  |  |  |  |
| G1-F6-2 |  |  |  |  |
| G1-F8-1 |  |  |  |  |
| G1-F8-2 |  |  |  |  |
| G1-F8-3 |  |  |  |  |
| G1-F8-4 |  |  |  |  |
| G1-F8-5 |  |  |  |  |
| G1-F8-6 |  |  |  |  |
| G1-F9-1 |  |  |  |  |
| G1-F9-2 |  |  |  |  |
| G1-F9-3 |  |  |  |  |
| G1-F9-4 |  |  |  |  |
| G1-GUARDA-1 |  |  |  |  |

## Después

Pendiente de redactar (T7).
