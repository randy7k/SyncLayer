<#
.SYNOPSIS
Instala en ~/.claude los archivos de SyncLayer (39: agentes, reglas, hook, guia, skills y lanzador), guiado por install-manifest.json.

.DESCRIPTION
Valida el manifiesto, verifica el origen (hash canonico), lee el estado previo, clasifica cada
archivo y muestra el plan. Sin -DryRun respalda lo que va a sobrescribir (verificado), copia con
el hook primero (temporal en la misma carpeta + movimiento), verifica el destino y escribe el
estado <Target>/synclayer-manifest.json. Nunca borra. No hace rollback: si falla, informa.
Tambien escribe <Target>/synclayer-source.json, un puntero a la carpeta de este script (solo si su contenido cambia; con
-DryRun no se escribe ni se menciona).
El origen debe estar en un disco fijo y sin enlaces, junctions ni puntos de reanalisis en su ruta (como exige el lanzador):
si no, exit 1 antes de escribir, tambien con -DryRun.

Configuracion: <Target>/synclayer-config.json es opcional y tiene tres campos, todos opcionales: level (entero
de 1 a 5; sin archivo, o con un objeto vacio, el nivel es 5), aliases (Fase 4: objeto rol a alias; se lee, se
valida entera, se muestra con una linea Alias: por alias y se aplica: el agente se instala en agents/<alias>.md con
name: <alias> y los textos gestionados cambian el nombre del rol por el alias; sin aliases o con aliases vacio no
cambia nada) y plans_dir (Fase 5: carpeta de planes, de 1 a 4 carpetas en minusculas separadas por /; se lee, se valida,
se muestra con una linea Planes: y se aplica: el literal docs/plans/ del cuerpo de atlas, de rules/agentes.md y de docs/agentes.md
se cambia por <carpeta>/; sin la clave, o igual a docs/plans, no cambia nada). Un archivo invalido, o una carpeta o un enlace con ese
nombre, detiene la instalacion con exit 1 antes de escribir nada (tambien con -DryRun). Con el nivel 1 a 4, el
instalador reescribe model: y effort: del frontmatter de los seis agentes modificables (atlas, sindri, anubis,
shakespeare, hermes, heimdall) con los valores de la tabla de niveles; salomon, hector, sherlock y el resto quedan como
el origen, o con alias si hay tabla efectiva; el hook, las veintiseis skills y el lanzador quedan siempre como el origen. El nivel 5 es el repositorio tal cual. El instalador nunca escribe, respalda ni borra
el archivo de configuracion.

Estado: esquema 2 (esquema 3, con dest por archivo, si algun archivo se escribe en una ruta distinta de la de su
rol: un agente con alias), por archivo el hash del origen (sha256), el hash de lo escrito (written) y el
nivel de la instalacion (level). La clasificacion compara el destino con el hash escrito por la
instalacion previa (written) y el origen con el manifiesto. Lee tambien el esquema 1 (copia del
manifiesto, de la Fase 1) y lo migra al reinstalar (el estado viejo va al respaldo). Un estado
ilegible, invalido o de otro esquema se trata como ausente: nunca produce ACTUALIZAR.

Hash canonico: SHA-256 (hex minusculas) de los bytes del archivo con cada CRLF sustituido por
LF. Un CR suelto no se toca; no se quita BOM ni se recodifica.

El manifiesto detecta deriva, corrupcion y ediciones sin regenerar. No autentica el origen.

Codigos de salida: 0 correcto; 1 uso o entorno; 2 el origen no coincide con el manifiesto;
3 cambios locales en el destino y falta -Force; 4 fallo la copia o la verificacion.

.PARAMETER Target
Carpeta de destino. Por defecto ~/.claude.

.PARAMETER BackupDir
Carpeta de respaldo. Por defecto <Target>-backup-<yyyyMMdd-HHmmss>.

.PARAMETER DryRun
Muestra el plan y no escribe nada.

.PARAMETER Force
Permite sobrescribir archivos con cambios locales (siempre con respaldo).

.PARAMETER Project
Modo proyecto (Fase 9): carpeta de un proyecto existente. Todo lo que el modo escribe, lee como destino, respalda y
verifica esta en <Project>\.claude; en -Target solo lee synclayer-config.json (nivel y alias de la global). Copia solo los
agentes modificables por nivel cuyo origen no lleva un bloque hooks: (los agentes con guarda no se copian: los
hooks: de una copia de proyecto no se ejecutan). El nivel sale de <Project>\.claude\synclayer-config.json (obligatorio, solo la
clave level); los alias y la carpeta de planes, de la global. El estado va en <Project>\.claude\synclayer-manifest.json. No
escribe el puntero, no crea -Project y no toca .gitignore ni .git. Sin -Project el instalador se comporta como siempre.
#>
[CmdletBinding()]
param(
    [string]$Target = (Join-Path $HOME '.claude'),
    [string]$BackupDir = '',
    [switch]$DryRun,
    [switch]$Force,
    [string]$Project = ''
)

Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

# Lista permitida: tres rutas fijas (rules/agentes.md, hooks/agent_guard.py, docs/agentes.md) y
# cualquier agents/<nombre>.md con nombre [a-z0-9_-]+. NO es una lista cerrada de nombres:
# hoy el repositorio instala 41 archivos, pero el patron acepta cualquier agente nuevo. Misma
# regex que ALLOWED de tools/build_manifest.py, pero con \z: en .NET \Z y $ aceptan un salto de
# linea final. El lookahead excluye los nombres reservados de Windows (con, prn, aux, nul,
# com0-9, lpt0-9). Desde la Fase 8 (T2) suma dos alternativas cerradas: las skills de la lista cerrada (veintiocho instaladas)
# skills/(sl|synclayer)-(status|level|alias|plans|dryrun|apply|handoff|clear|prd|backlog|sprint|release|board|planner)/SKILL.md y synclayer/launcher.py.
# Fase 13A (T10): suma prd, backlog y sprint (seis rutas; las skills llegan en T11 a T13).
# Fase 13B (T5): suma release (dos rutas; las dos skills llegan en la misma tarea).
# c05 (T6): suma board (dos rutas; las dos skills llegan en la misma tarea).
# c34: suma planner (dos rutas; las dos skills llegan en la misma tarea).
# Las mayusculas de cada caracter estan fijas: las tablas @{} de Read-State y Get-ManifestEntries no distinguen
# mayusculas, asi que no se admite [A-Za-z] ni IgnoreCase sin pasarlas antes a Dictionary ordinal.
#
# Codigos de salida por fase (inconsistencia documentada, T6 la recoge en el README): un punto de
# reanalisis hallado al clasificar o al respaldar (antes de escribir en el destino) da exit 1; uno
# hallado al copiar, al verificar o al escribir el estado (ya se escribio algo, o se pudo escribir
# fuera) da exit 4. Igual con un archivo bloqueado: antes de escribir es exit 1; al escribir, 4.
$AllowedPattern = '^(agents/(?!(con|prn|aux|nul|com[0-9]|lpt[0-9])\.)[a-z0-9_-]+\.md|rules/agentes\.md|hooks/agent_guard\.py|docs/agentes\.md|skills/(sl|synclayer)-(status|level|alias|plans|dryrun|apply|handoff|clear|prd|backlog|sprint|release|board|planner)/SKILL\.md|synclayer/launcher\.py)\z'
$StateName = 'synclayer-manifest.json'
# Puntero al clon (Fase 8, T3): <Target>/synclayer-source.json. Lo escribe el instalador, no es un archivo gestionado.
$SourceName = 'synclayer-source.json'
$ManifestName = 'install-manifest.json'
# Tamano maximo del estado previo que se interpreta (entrada no confiable): el de 39 archivos son
# unos 7 KB; un estado mayor se trata como no valido.
$StateMaxBytes = 1048576
# Modo proyecto (Fase 9, T1): $true hace que Read-State trate el estado como entrada no confiable de un proyecto (solo agents/<rol>.md de un rol de copia, Fase 11 T3).
$script:StrictProjectState = $false
$script:StrictProjectRoles = $null
# Archivo de configuracion del nivel (Fase 3): <Target>/synclayer-config.json, lo escribe el usuario a mano.
# Es entrada no confiable: tope de tamano, validacion cerrada y el instalador solo lo lee (una vez).
$ConfigName = 'synclayer-config.json'
$ConfigMaxBytes = 65536

# Datos de los alias de agentes (Fase 4). Listas cerradas, una por linea; las usa Get-AliasTableProblem
# (validacion de la clave aliases). Contrato con tests/test_aliases.py y tests/test_install.py: $AliasRoles son los nombres de
# los archivos de la carpeta agents; $ReservedAliases, los agentes integrados de Claude Code (en minuscula: la sensibilidad a
# mayusculas no esta documentada); $YamlWords, los escalares que YAML no lee como cadena en name:.
$AliasRoles = @('anubis', 'atlas', 'hector', 'heimdall', 'hermes', 'salomon', 'shakespeare', 'sherlock', 'sindri')
$ReservedAliases = @('explore', 'plan', 'general-purpose', 'claude', 'statusline-setup', 'claude-code-guide', 'web-fetch', 'fork', 'output-style-setup')
$YamlWords = @('true', 'false', 'null', 'yes', 'no', 'on', 'off', 'y', 'n')

# Nombres anteriores de los agentes (Fase 6): pares 'viejo|nuevo', una definicion por linea (contrato con las pruebas, que
# inyectan pares con patch_script tras la linea que empieza por la variable). Dato del script, no entrada. Los usan
# Get-LegacyNewName (el huerfano de un nombre anterior sale como cambio de nombre, con su aviso) y Get-AliasTableProblem (una
# clave de aliases con un nombre anterior da un motivo fijo). Get-LegacyTableProblem la valida al arrancar. Lleva los ocho
# pares del renombrado (T7 de la Fase 6); con la lista vacia el mecanismo no hace nada.
$LegacyRoles = @('oracle|heimdall', 'scout|hermes', 'forge|sindri', 'sentinel|anubis', 'auditor|salomon', 'shield|hector', 'debugger|sherlock', 'scribe|shakespeare')

# Datos de la carpeta de planes (Fase 5, clave plans_dir). Los usa Get-PlansDirProblem (validacion) y ConvertTo-PlansBytes
# (T3, aplicacion a los textos; $PlansDirDefault es el literal que se reemplaza): una definicion por linea. Contrato con
# tests/test_plans.py y tests/plans_ref.py: son los mismos que los de la referencia. $PlansDirPattern: de una a cuatro
# carpetas separadas por /, en minusculas; el alfabeto cerrado [a-z0-9_/-] impide salir del code span donde se inserta y romper el Markdown. El valor es
# texto de un alfabeto cerrado (puede formar palabras unidas por guiones; quien edita la configuracion ya puede editar los
# agentes). En .NET la expresion usa \z (con \Z y $ un salto de linea final pasaria).
$PlansDirDefault = 'docs/plans'
$PlansDirPattern = '^[a-z0-9][a-z0-9_-]{0,31}(/[a-z0-9][a-z0-9_-]{0,31}){0,3}\z'
$PlansDirMaxLength = 64

# Tabla de niveles (Fase 3). La usa el renderizado de los niveles 1 a 4 (ConvertTo-LevelBytes). Una fila
# por linea, nivel|agente|modelo|esfuerzo, con - para "sin effort:". El nivel 5 es el repositorio y
# no tiene filas. salomon, hector y sherlock no estan: quedan fijos en todos los niveles. Contrato
# con tests/test_levels.py: la tabla documentada en el README (entre los marcadores de niveles) debe
# tener las mismas celdas. Es un orden razonado, no una medicion.
$LevelAgents = @('atlas', 'sindri', 'anubis', 'shakespeare', 'hermes', 'heimdall')
$AllowedModels = @('opus', 'sonnet', 'haiku')
$AllowedEfforts = @('-', 'low', 'medium', 'high', 'xhigh', 'max')
$LevelRows = @(
    '4|atlas|opus|-',
    '4|sindri|sonnet|-',
    '4|anubis|sonnet|-',
    '4|shakespeare|sonnet|-',
    '4|hermes|sonnet|-',
    '4|heimdall|haiku|-',
    '3|atlas|opus|medium',
    '3|sindri|sonnet|-',
    '3|anubis|sonnet|-',
    '3|shakespeare|sonnet|medium',
    '3|hermes|sonnet|-',
    '3|heimdall|haiku|-',
    '2|atlas|sonnet|medium',
    '2|sindri|sonnet|medium',
    '2|anubis|sonnet|-',
    '2|shakespeare|sonnet|low',
    '2|hermes|sonnet|medium',
    '2|heimdall|haiku|-',
    '1|atlas|sonnet|medium',
    '1|sindri|sonnet|low',
    '1|anubis|sonnet|medium',
    '1|shakespeare|haiku|medium',
    '1|hermes|sonnet|low',
    '1|heimdall|haiku|-'
)

# Modelo del origen (nivel 5) de los seis agentes de $LevelAgents, rol|modelo, en el mismo orden. Es lo que debe decir la celda de
# modelo de los dos catalogos en el origen (ConvertTo-LevelCatalogBytes, Fase 8, T4); una prueba lo ata al model: de agents/.
$CatalogOrigin = @('atlas|claude-fable-5-2', 'sindri|sonnet', 'anubis|sonnet', 'shakespeare|sonnet', 'hermes|sonnet', 'heimdall|haiku')

# Devuelve el primer problema de la tabla de niveles (texto) o $null si es coherente: 24 filas
# unicas (niveles 1 a 4 por los seis agentes), agente en $LevelAgents, modelo y esfuerzo en las
# listas cerradas.
function Get-LevelTableProblem {
    if ($LevelRows.Count -ne 24) {
        return ('se esperaban 24 filas y hay ' + $LevelRows.Count)
    }
    $seen = @{}
    foreach ($row in $LevelRows) {
        $parts = ([string]$row).Split('|')
        if ($parts.Count -ne 4) {
            return ('fila mal formada: ' + (Format-Safe ([string]$row)))
        }
        if ($parts[0] -cnotmatch '^[1-4]$') {
            return ('nivel fuera de 1 a 4 en la fila ' + (Format-Safe ([string]$row)))
        }
        if ($LevelAgents -cnotcontains $parts[1]) {
            return ('agente fuera de la lista en la fila ' + (Format-Safe ([string]$row)))
        }
        if ($AllowedModels -cnotcontains $parts[2]) {
            return ('modelo fuera de la lista en la fila ' + (Format-Safe ([string]$row)))
        }
        if ($AllowedEfforts -cnotcontains $parts[3]) {
            return ('esfuerzo fuera de la lista en la fila ' + (Format-Safe ([string]$row)))
        }
        $key = $parts[0] + '|' + $parts[1]
        if ($seen.ContainsKey($key)) {
            return ('fila repetida: nivel ' + $parts[0] + ' agente ' + $parts[1])
        }
        $seen[$key] = $true
    }
    return $null
}

# Devuelve el primer problema de la tabla de nombres anteriores (motivo fijo) o $null si es coherente: cada fila
# 'viejo|nuevo' con dos partes que casan [a-z][a-z0-9_-]{0,63}, viejos unicos, ningun viejo en $AliasRoles y todo nuevo
# en $AliasRoles. Comparaciones ordinales y expresiones sin IgnoreCase. Vacia es valida.
function Get-LegacyTableProblem {
    $opts = [System.Text.RegularExpressions.RegexOptions]::CultureInvariant
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::Ordinal)
    foreach ($row in $LegacyRoles) {
        $parts = ([string]$row).Split('|')
        if ($parts.Count -ne 2) { return 'fila mal formada' }
        foreach ($part in $parts) {
            if (-not [regex]::IsMatch($part, '^[a-z][a-z0-9_-]{0,63}\z', $opts)) { return 'nombre con formato invalido' }
        }
        if (-not $seen.Add($parts[0])) { return 'nombre anterior repetido' }
        if (Test-OrdinalIn $AliasRoles $parts[0]) { return 'un nombre anterior es un agente vigente' }
        if (-not (Test-OrdinalIn $AliasRoles $parts[1])) { return 'un nombre nuevo no es un agente vigente' }
    }
    return $null
}

# Nombre nuevo (sin ruta) de un nombre anterior de $LegacyRoles, o $null si no esta. Comparacion ordinal; solo lee la lista.
function Get-LegacyNewName($Old) {
    if (-not ($Old -is [string])) { return $null }
    foreach ($row in $LegacyRoles) {
        $parts = ([string]$row).Split('|')
        if ($parts.Count -eq 2 -and (Test-OrdinalEqual $parts[0] $Old)) { return $parts[1] }
    }
    return $null
}

# Modo proyecto (Fase 9, T1, D18 y D21): $true si ALGUNA linea del frontmatter del agente (bytes canonicos del origen) contiene la
# palabra hook sin distinguir mayusculas (criterio CONSERVADOR: no intenta entender el YAML, asi que hooks:, Hooks:, "hooks":, con
# tabuladores, espacios, comillas o sangria, o un hook escrito de otra forma, excluyen el agente; un falso positivo solo deja un agente
# sin copiar). Funcion PURA. Motivo: los hooks: del frontmatter de una copia de proyecto no se ejecutan (V4 e), asi que un agente con
# guarda no se copia. Lanza ante un frontmatter que no entiende (primera linea distinta de tres guiones o sin cierre); el llamador lo
# convierte en exit 1.
function Test-FrontmatterHasHooks([byte[]]$Canon) {
    $ord = [System.StringComparison]::Ordinal
    $latin1 = [System.Text.Encoding]::GetEncoding(28591)
    $lines = $latin1.GetString($Canon).Split([char]10)
    if ($lines.Count -lt 2 -or -not [string]::Equals($lines[0], '---', $ord)) { throw 'la primera linea no es ---' }
    $close = -1
    for ($i = 1; $i -lt $lines.Count; $i++) {
        if ([string]::Equals($lines[$i], '---', $ord)) { $close = $i; break }
    }
    if ($close -lt 0) { throw 'frontmatter sin cierre' }
    for ($i = 1; $i -lt $close; $i++) {
        if ($lines[$i].IndexOf('hook', [System.StringComparison]::OrdinalIgnoreCase) -ge 0) { return $true }
    }
    return $false
}

# Modo proyecto (Fase 9, T1): codigo C# de la identidad de carpeta (solo ASCII). Se compila una vez con Add-Type y solo en modo proyecto.
$FolderIdSource = @'
using System;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;
public static class SyncLayerFolderId {
    [StructLayout(LayoutKind.Sequential)]
    struct FT { public uint Low; public uint High; }
    [StructLayout(LayoutKind.Sequential)]
    struct INFO {
        public uint Attributes; public FT Creation; public FT Access; public FT Write;
        public uint Volume; public uint SizeHigh; public uint SizeLow; public uint Links; public uint IndexHigh; public uint IndexLow;
    }
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern SafeFileHandle CreateFileW(string name, uint access, uint share, IntPtr security, uint disposition, uint flags, IntPtr template);
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool GetFileInformationByHandle(SafeFileHandle handle, out INFO info);
    public static string Get(string path) {
        using (SafeFileHandle h = CreateFileW(path, 0x80, 7, IntPtr.Zero, 3, 0x02000000, IntPtr.Zero)) {
            if (h.IsInvalid) { return null; }
            INFO i;
            if (!GetFileInformationByHandle(h, out i)) { return null; }
            return i.Volume.ToString("x8") + ":" + i.IndexHigh.ToString("x8") + ":" + i.IndexLow.ToString("x8");
        }
    }
}
'@

# Modo proyecto (Fase 9, T1): identidad (volumen:indice de archivo) de una carpeta EXISTENTE, tomada del destino final (sigue junctions y
# enlaces). Las carpetas se comparan por lo que SON y no por como se escriben (punto final, nombre corto 8.3, junction en una carpeta
# superior, la junction Documents and Settings). $null si la carpeta no existe; si existe y no se puede obtener, lanza (el llamador da
# exit 1: falla cerrado). El motivo es fijo y nunca lleva la ruta.
function Get-FolderIdentity([string]$Path) {
    if (-not [System.IO.Directory]::Exists($Path)) { return $null }
    if (-not ('SyncLayerFolderId' -as [type])) {
        Add-Type -TypeDefinition $FolderIdSource -ErrorAction Stop
    }
    $id = [SyncLayerFolderId]::Get($Path)
    if ([string]::IsNullOrEmpty($id)) { throw 'no se pudo obtener la identidad de una carpeta' }
    return $id
}

# Modo proyecto (Fase 9, T1): cadena de identidades de una ruta (existente o no): Ids = identidad de cada carpeta existente desde la mas
# profunda hasta la raiz (la propia ruta incluida si existe), Deep = la mas profunda que existe, Rest = componentes por debajo de Deep
# (la parte que no existe). Lanza si ninguna existe.
function Get-PathChain([string]$Path) {
    $seps = [char[]]@([char]92, [char]47)
    $ids = New-Object System.Collections.Generic.List[string]
    $rest = New-Object System.Collections.Generic.List[string]
    $cur = $Path
    if ($cur.Length -gt 3) { $cur = $cur.TrimEnd($seps) }
    while (-not [string]::IsNullOrEmpty($cur)) {
        $id = Get-FolderIdentity $cur
        if ($null -ne $id) { $ids.Add($id) }
        elseif ($ids.Count -eq 0) { $rest.Insert(0, [System.IO.Path]::GetFileName($cur)) }
        $cur = [System.IO.Path]::GetDirectoryName($cur)
    }
    if ($ids.Count -eq 0) { throw 'no se pudo resolver una carpeta' }
    return @{ Ids = $ids; Deep = $ids[0]; Rest = $rest }
}

# Modo proyecto (Fase 9, T1): problemas de -Project (ya resuelto a ruta absoluta) y de su .claude frente a -Target. Devuelve un
# motivo fijo, sin la ruta, o $null si es valido: ni UNC ni de dispositivo ni raiz de unidad; ningun componente termina en punto o
# espacio ni tiene forma de nombre corto (~digito); existe y es una carpeta (no se crea); ni ella ni NINGUNA carpeta superior ni
# .claude ni .claude\agents son archivos o puntos de reanalisis; ni es ni contiene la carpeta personal (HOME y USERPROFILE); su .claude
# no es -Target ni lo contiene ni esta dentro de el, y el proyecto no contiene a -Target; su .claude no lleva marcas de una instalacion
# global. Las comparaciones de carpetas son por IDENTIDAD (Get-FolderIdentity), con el texto solo como apoyo.
function Get-ProjectProblem([string]$ProjectFull, [string]$TargetFull) {
    $ci = [System.StringComparison]::OrdinalIgnoreCase
    $ord = [System.StringComparison]::Ordinal
    $bs = [string][char]92
    $seps = [char[]]@([char]92, [char]47)
    if ($ProjectFull.StartsWith($bs + $bs, $ord) -or $ProjectFull.StartsWith('//', $ord)) {
        return 'no puede ser una ruta UNC ni de dispositivo'
    }
    $trimmed = $ProjectFull.TrimEnd($seps)
    $rootTrimmed = [System.IO.Path]::GetPathRoot($ProjectFull).TrimEnd($seps)
    if ([string]::Equals($trimmed, $rootTrimmed, $ci)) { return 'no puede ser la raiz de una unidad' }
    foreach ($part in $ProjectFull.Split($seps)) {
        if ($part.Length -gt 0 -and ($part.EndsWith('.', $ord) -or $part.EndsWith(' ', $ord))) {
            return 'un componente de la ruta termina en punto o espacio'
        }
        if ([regex]::IsMatch($part, '~[0-9]')) { return 'un componente de la ruta tiene forma de nombre corto (~digito)' }
    }
    if (-not [System.IO.Directory]::Exists($ProjectFull)) {
        if ([System.IO.File]::Exists($ProjectFull)) { return 'es un archivo, no una carpeta' }
        return 'la carpeta no existe (el instalador no la crea)'
    }
    $walk = $trimmed
    while (-not [string]::IsNullOrEmpty($walk)) {
        if (Test-IsReparse $walk) {
            if ([string]::Equals($walk, $trimmed, $ci)) { return 'es un punto de reanalisis (enlace simbolico o junction)' }
            return 'una de sus carpetas superiores es un punto de reanalisis (enlace simbolico o junction)'
        }
        $walk = [System.IO.Path]::GetDirectoryName($walk)
    }
    $claude = Join-Path $ProjectFull '.claude'
    if ([System.IO.File]::Exists($claude)) { return 'su carpeta .claude es un archivo' }
    if (Test-IsReparse $claude) { return 'su carpeta .claude es un punto de reanalisis' }
    $agents = Join-Path $claude 'agents'
    if ([System.IO.File]::Exists($agents)) { return 'su carpeta .claude/agents es un archivo' }
    if (Test-IsReparse $agents) { return 'su carpeta .claude/agents es un punto de reanalisis' }
    $idP = Get-FolderIdentity $ProjectFull
    foreach ($homeCandidate in @([string]$HOME, [System.Environment]::GetEnvironmentVariable('USERPROFILE'))) {
        if (-not [string]::IsNullOrEmpty($homeCandidate)) {
            if ([string]::Equals($homeCandidate.TrimEnd($seps), $trimmed, $ci)) { return 'es la carpeta personal (no es un proyecto)' }
            $homeChain = Get-PathChain $homeCandidate
            if ($homeChain.Rest.Count -eq 0 -and [string]::Equals($homeChain.Deep, $idP, $ord)) { return 'es la carpeta personal (no es un proyecto)' }
            if ($homeChain.Ids.Contains($idP)) { return 'contiene la carpeta personal (no es un proyecto)' }
        }
    }
    $claudeTrim = $claude.TrimEnd($seps)
    $targetTrim = $TargetFull.TrimEnd($seps)
    if ([string]::Equals($claudeTrim, $targetTrim, $ci)) { return 'su carpeta .claude es -Target (la carpeta personal no es un proyecto)' }
    if (($claudeTrim + $bs).StartsWith(($targetTrim + $bs), $ci)) { return 'su carpeta .claude esta dentro de -Target' }
    if (($targetTrim + $bs).StartsWith(($claudeTrim + $bs), $ci)) { return 'su carpeta .claude contiene a -Target' }
    $claudeExists = [System.IO.Directory]::Exists($claude)
    $idC = $null
    if ($claudeExists) { $idC = Get-FolderIdentity $claude }
    $chainT = Get-PathChain $TargetFull
    $inClaude = $false
    $isClaude = $false
    if ($claudeExists) {
        if ($chainT.Ids.Contains($idC)) {
            $inClaude = $true
            if ($chainT.Rest.Count -eq 0 -and [string]::Equals($chainT.Deep, $idC, $ord)) { $isClaude = $true }
        }
    }
    elseif ([string]::Equals($chainT.Deep, $idP, $ord) -and $chainT.Rest.Count -gt 0 -and
        [string]::Equals($chainT.Rest[0].TrimEnd([char]46, [char]32), '.claude', $ci)) {
        $inClaude = $true
        if ($chainT.Rest.Count -eq 1) { $isClaude = $true }
    }
    if ($isClaude) { return 'su carpeta .claude es -Target (la carpeta personal no es un proyecto)' }
    if ($inClaude) { return 'su carpeta .claude contiene a -Target' }
    $chainP = Get-PathChain $ProjectFull
    $idT = Get-FolderIdentity $TargetFull
    if ($null -ne $idT -and $chainP.Ids.Contains($idT)) { return 'su carpeta .claude esta dentro de -Target' }
    if ($chainT.Ids.Contains($idP)) { return 'el proyecto contiene a -Target (-Target esta dentro del proyecto)' }
    foreach ($mark in @('synclayer-source.json', 'hooks/agent_guard.py', 'rules/agentes.md')) {
        if ([System.IO.File]::Exists((Join-Path $claude $mark))) {
            return ('su carpeta .claude parece una instalacion global (trae ' + $mark + '): no es la de un proyecto')
        }
    }
    return $null
}

# Origen del puntero en el disco (Fase 11, T2): lo que el lanzador comprueba tocando el disco y Get-SourceProblem (texto
# puro) no puede. Rechaza con un mensaje fijo, sin la ruta (falla cerrado en cada duda): (1) una unidad que no es de tipo
# Fixed (extraible, CD, disco RAM, red, desconocida, letra inexistente o consulta que falla); (2) un componente de la ruta,
# desde la raiz de la unidad, que no existe, que no se puede listar o que es un punto de reanalisis (junction, enlace
# simbolico, marcador de archivos en la nube): se mira el atributo del propio componente, sin seguir el enlace. Nombres
# cortos 8.3: cada componente se busca por nombre en su carpeta, y la busqueda devuelve el nombre largo real; la ruta
# resultante (la que el lanzador veria tras realpath) vuelve a pasar por Get-SourceProblem, asi un nombre corto cuyo nombre largo trae un
# caracter prohibido no se cuela. El tipo de unidad esta en una sola linea ($driveType = ...) para que las pruebas lo
# falseen con patch_script; no hay parametro ni variable de entorno que lo cambie. Se llama tras Get-SourceProblem.
function Get-SourceDiskProblem([string]$Path) {
    $fixed = 'error: la carpeta de install.ps1 no es un origen valido: debe estar en un disco fijo y ninguna carpeta de su ruta puede ser un enlace, una junction ni un punto de reanalisis (por ejemplo una carpeta en la nube). Ejecuta install.ps1 desde la ruta real del clon, en un disco fijo. No se escribio nada.'
    if ([string]::IsNullOrEmpty($Path) -or $Path.Length -lt 3) { return $fixed }
    try {
        $driveType = (New-Object System.IO.DriveInfo $Path.Substring(0, 3)).DriveType
        $rootAttr = [int][System.IO.File]::GetAttributes($Path.Substring(0, 3))
    }
    catch {
        return $fixed
    }
    if ($driveType -ne [System.IO.DriveType]::Fixed) { return $fixed }
    # La raiz de la unidad tambien se mira (el lanzador hace lstat de ella): un reanalisis en X:\ (unidad de subst sobre una junction) se rechaza.
    if (($rootAttr -band 1024) -ne 0) { return $fixed }
    $current = $Path.Substring(0, 3)
    foreach ($part in $Path.Substring(3).Split(@([char]92, [char]47))) {
        if ($part.Length -eq 0) { continue }
        try {
            $found = @((New-Object System.IO.DirectoryInfo $current).GetFileSystemInfos($part))
        }
        catch {
            return $fixed
        }
        if ($found.Count -ne 1) { return $fixed }
        # GetFileSystemInfos usa el componente como PATRON y .NET Framework le recorta los caracteres finales (NBSP, espacios, controles):
        # sin esta igualdad se inspeccionaria una carpeta hermana. El nombre devuelto debe ser el pedido (ordinal, sin mayusculas) o,
        # si el componente tiene la forma estricta de un nombre corto 8.3 (sin caracteres recortables al final), se acepta el nombre largo.
        $sameName = [string]::Equals($found[0].Name, $part, [System.StringComparison]::OrdinalIgnoreCase)
        $short83 = [regex]::IsMatch($part, '^[A-Za-z0-9_$!#%&\x27()@^{}-]{1,6}~[0-9]{1,6}(\.[A-Za-z0-9_$!#%&\x27()@^{}-]{1,3})?\z')
        if (-not ($sameName -or $short83)) { return $fixed }
        if (([int]$found[0].Attributes -band 1024) -ne 0) { return $fixed }
        $current = $found[0].FullName
    }
    # $current es la ruta con los nombres largos reales: el mismo texto que vera el lanzador tras resolverla.
    return (Get-SourceProblem $current)
}

# Canales de salida: stdout lleva el plan y las notas informativas (p. ej. HUERFANO); stderr lleva
# los avisos (algo anomalo que no detiene) y los errores. Los mensajes con rutas o textos externos
# pasan por Format-Safe: solo ASCII imprimible, el resto como \uXXXX.
function Write-Out([string]$Text) {
    [Console]::Out.WriteLine($Text)
}

function Write-Err([string]$Text) {
    [Console]::Error.WriteLine($Text)
}

function Stop-Install([int]$Code, [string]$Message) {
    Write-Err $Message
    exit $Code
}

function Format-Safe([string]$Text) {
    $sb = New-Object System.Text.StringBuilder
    foreach ($ch in $Text.ToCharArray()) {
        $code = [int]$ch
        if ($code -ge 0x20 -and $code -le 0x7E) {
            [void]$sb.Append($ch)
        }
        else {
            [void]$sb.Append('\u' + $code.ToString('x4'))
        }
    }
    return $sb.ToString()
}

# Mensaje de la causa original (sin el envoltorio de PowerShell), ya escapado.
function Get-ErrorText($ErrorRecord) {
    $ex = $ErrorRecord.Exception
    while ($null -ne $ex.InnerException) { $ex = $ex.InnerException }
    return Format-Safe $ex.Message.Trim()
}

# Igualdad ORDINAL de cadenas: -ceq compara segun la cultura e ignora caracteres como NUL (U+0000) o el
# guion blando (U+00AD), asi que no vale para texto no confiable (claves y valores de un JSON).
function Test-OrdinalEqual($A, $B) {
    return (($A -is [string]) -and ($B -is [string]) -and [string]::Equals($A, $B, [System.StringComparison]::Ordinal))
}

# Pertenencia ordinal a una lista cerrada de cadenas.
function Test-OrdinalIn($List, $Item) {
    foreach ($candidate in $List) {
        if (Test-OrdinalEqual $candidate $Item) { return $true }
    }
    return $false
}

# Busca la propiedad distinguiendo mayusculas y de forma ordinal (PSObject.Properties[nombre] no las distingue).
function Get-PropRaw($Object, [string]$Name) {
    if ($null -eq $Object) { return $null }
    foreach ($p in $Object.PSObject.Properties) {
        if (Test-OrdinalEqual $p.Name $Name) { return $p }
    }
    return $null
}

function Get-Prop($Object, [string]$Name) {
    $prop = Get-PropRaw $Object $Name
    if ($null -eq $prop) { return $null }
    return $prop.Value
}

# Ruta absoluta del sistema de archivos. Rechaza otros proveedores (HKCU:\...) y rutas no absolutas.
function Resolve-FsPath([string]$Path, [string]$What) {
    $provider = $null
    $drive = $null
    $full = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path, [ref]$provider, [ref]$drive)
    if ($null -eq $provider -or $provider.Name -ne 'FileSystem' -or -not [System.IO.Path]::IsPathRooted($full)) {
        Stop-Install 1 ('error: ' + $What + ' debe ser una ruta del sistema de archivos: ' + (Format-Safe $Path))
    }
    return $full
}

function Get-Sha256Hex([byte[]]$Bytes) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $hash = $sha.ComputeHash($Bytes)
    }
    finally {
        $sha.Dispose()
    }
    $sb = New-Object System.Text.StringBuilder
    foreach ($b in $hash) { [void]$sb.Append($b.ToString('x2')) }
    return $sb.ToString()
}

# Bytes canonicos: cada CRLF pasa a LF (ISO-8859-1: un byte, un caracter). Son los que se escriben.
function ConvertTo-CanonicalBytes([byte[]]$Bytes) {
    $latin1 = [System.Text.Encoding]::GetEncoding(28591)
    $text = $latin1.GetString($Bytes).Replace("`r`n", "`n")
    return , $latin1.GetBytes($text)
}

function Get-CanonicalHash([string]$FilePath) {
    $canon = ConvertTo-CanonicalBytes ([System.IO.File]::ReadAllBytes($FilePath))
    return Get-Sha256Hex $canon
}

# Crea un archivo nuevo (CreateNew: nunca pisa uno existente) y lo vuelca a disco. Si se pasa Flag,
# Flag.Created pasa a $true justo al abrir el archivo: asi el llamador sabe que el archivo es suyo
# (si CreateNew falla porque el nombre ya existia, no es suyo y no debe borrarlo).
function Write-NewFile([string]$Path, [byte[]]$Bytes, [hashtable]$Flag = $null) {
    $fs = New-Object System.IO.FileStream($Path, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
    if ($null -ne $Flag) { $Flag.Created = $true }
    try {
        $fs.Write($Bytes, 0, $Bytes.Length)
        $fs.Flush($true)
    }
    finally {
        $fs.Dispose()
    }
}

# Escritura atomica: temporal en la misma carpeta y movimiento sobre el destino. Un archivo
# existente se reemplaza con File.Replace; uno nuevo se mueve (Move falla si ya aparecio otro).
# El temporal propio se borra si algo falla (y solo si lo creamos nosotros); nunca queda un
# destino a medias. Excepcion: si File.Replace falla con ERROR_UNABLE_TO_MOVE_REPLACEMENT_2 (1177,
# el reemplazado pudo quedar con otro nombre) el temporal es la unica copia nueva: no se borra y su
# ruta va en el mensaje.
function Write-Atomic([string]$Dest, [byte[]]$Bytes, [bool]$Existing) {
    $dir = [System.IO.Path]::GetDirectoryName($Dest)
    [void][System.IO.Directory]::CreateDirectory($dir)
    $tmp = Join-Path $dir ('.synclayer-' + [guid]::NewGuid().ToString('N') + '.tmp')
    $flag = @{ Created = $false }
    $keepTmp = $false
    try {
        Write-NewFile $tmp $Bytes $flag
        if ($Existing) {
            try {
                [System.IO.File]::Replace($tmp, $Dest, [NullString]::Value)
            }
            catch {
                $ex = $_.Exception
                while ($null -ne $ex.InnerException) { $ex = $ex.InnerException }
                if (($ex.HResult -band 0xFFFF) -eq 1177) {
                    $keepTmp = $true
                    throw ('no se pudo completar el reemplazo (' + (Get-ErrorText $_) + '). El archivo a reemplazar pudo quedar con otro nombre; la copia nueva esta en ' + (Format-Safe $tmp) + ' y no se borra.')
                }
                throw
            }
        }
        else {
            [System.IO.File]::Move($tmp, $Dest)
        }
    }
    finally {
        if ($flag.Created -and -not $keepTmp -and [System.IO.File]::Exists($tmp)) { [System.IO.File]::Delete($tmp) }
    }
}

# Punto de reanalisis (junction, enlace simbolico, punto de montaje): atributo ReparsePoint del
# elemento mismo, sin seguir el enlace. Lo que no existe no lo es. Cualquier otro error se propaga.
function Test-IsReparse([string]$Path) {
    try {
        $attr = [System.IO.File]::GetAttributes($Path)
    }
    catch {
        $ex = $_.Exception
        while ($null -ne $ex.InnerException) { $ex = $ex.InnerException }
        if (@('FileNotFoundException', 'DirectoryNotFoundException') -contains $ex.GetType().Name) { return $false }
        throw
    }
    return (($attr -band [System.IO.FileAttributes]::ReparsePoint) -ne 0)
}

# Primer punto de reanalisis en Root, en cada carpeta intermedia de Rel o en Rel mismo; $null si no hay.
function Find-Reparse([string]$Root, [string]$Rel) {
    $cur = $Root
    if (Test-IsReparse $cur) { return $cur }
    foreach ($part in $Rel.Split('/')) {
        $cur = Join-Path $cur $part
        if (Test-IsReparse $cur) { return $cur }
    }
    return $null
}

function Get-ReparseText([string]$Path) {
    return ((Format-Safe $Path) + ' es un punto de reanalisis (enlace simbolico, junction o punto de montaje). No se escribe a traves de enlaces.')
}

function Get-ReparseMessage([string]$Path) {
    return ('error: ' + (Get-ReparseText $Path))
}

# Problema para abrir un archivo existente con acceso de escritura sin bloquear a nadie (uso
# compartido o ACL); $null si se puede.
function Get-OpenProblem([string]$Path) {
    try {
        $fs = [System.IO.File]::Open($Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::ReadWrite)
        $fs.Dispose()
        return $null
    }
    catch {
        return (Get-ErrorText $_)
    }
}

# Entradas ACE explicitas (no heredadas) que permiten escribir, cambiar permisos o borrar a alguien que
# no sea el usuario actual, SYSTEM, Administradores ni CREATOR OWNER. Devuelve los SID. Es un aviso de
# mejor esfuerzo: si no se puede leer la ACL no se dice nada.
function Get-ForeignWriteAces([string]$Path) {
    $found = New-Object System.Collections.Generic.List[string]
    try {
        if ([System.Environment]::OSVersion.Platform -ne [System.PlatformID]::Win32NT) { return , $found }
        $acl = Get-Acl -LiteralPath $Path
        $ok = @([System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value, 'S-1-5-18', 'S-1-5-32-544', 'S-1-3-0')
        $mask = [System.Security.AccessControl.FileSystemRights]'WriteData, AppendData, Delete, ChangePermissions, TakeOwnership'
        foreach ($rule in $acl.GetAccessRules($true, $false, [System.Security.Principal.SecurityIdentifier])) {
            if ($rule.AccessControlType -eq [System.Security.AccessControl.AccessControlType]::Allow -and
                (($rule.FileSystemRights -band $mask) -ne 0) -and ($ok -notcontains $rule.IdentityReference.Value)) {
                $found.Add($rule.IdentityReference.Value)
            }
        }
    }
    catch {
        return , (New-Object System.Collections.Generic.List[string])
    }
    return , $found
}

function Test-IsReadOnly([string]$Path) {
    return (([System.IO.File]::GetAttributes($Path) -band [System.IO.FileAttributes]::ReadOnly) -ne 0)
}

function ConvertTo-LocalPath([string]$Root, [string]$Relative) {
    return Join-Path $Root $Relative.Replace('/', [System.IO.Path]::DirectorySeparatorChar)
}

# Lee y valida un manifiesto. Devuelve @{ Order = lista de rutas; Hashes = ruta -> hash }.
# Lanza una excepcion con un mensaje claro si algo no cumple.
function Read-Manifest([string]$FilePath) {
    $bytes = [System.IO.File]::ReadAllBytes($FilePath)
    $text = (New-Object System.Text.UTF8Encoding($false)).GetString($bytes).TrimStart([char]0xFEFF)
    try {
        $m = $text | ConvertFrom-Json
    }
    catch {
        throw 'JSON invalido (no se puede interpretar el archivo)'
    }
    $schema = Get-Prop $m 'schema'
    if (-not (($schema -is [int] -or $schema -is [long]) -and $schema -eq 1)) {
        throw 'schema debe ser 1'
    }
    if (-not (Test-OrdinalEqual (Get-Prop $m 'algorithm') 'sha256')) {
        throw 'algorithm debe ser sha256'
    }
    $entries = Get-ManifestEntries $m
    return @{ Order = $entries.Order; Hashes = $entries.Hashes }
}

# Valida la lista files de un manifiesto o de un estado (rutas de la lista permitida, sin duplicados,
# sha256 de 64 hex en minuscula). Devuelve @{ Order; Hashes; Files }. Lanza si algo no cumple.
function Get-ManifestEntries($m) {
    $filesProp = Get-PropRaw $m 'files'
    if ($null -eq $filesProp) { throw 'falta la lista files' }
    $files = $filesProp.Value
    if (-not ($files -is [object[]])) { throw 'files debe ser una lista' }
    if ($files.Count -eq 0) { throw 'la lista files esta vacia' }
    $order = New-Object System.Collections.Generic.List[string]
    $hashes = @{}
    foreach ($entry in $files) {
        $path = Get-Prop $entry 'path'
        $hash = Get-Prop $entry 'sha256'
        if (-not ($path -is [string])) { throw 'una entrada de files no tiene path de texto' }
        if ($path.Contains('..') -or $path.Contains('\') -or $path.Contains(':') -or $path.StartsWith('/')) {
            throw ('ruta no permitida (absoluta, con .., \ o :): ' + (Format-SafeShort $path))
        }
        if ($path -cnotmatch $AllowedPattern) {
            throw ('ruta fuera de la lista permitida: ' + (Format-SafeShort $path))
        }
        if ($hashes.ContainsKey($path)) { throw ('ruta duplicada: ' + (Format-SafeShort $path)) }
        if (-not ($hash -is [string]) -or $hash -cnotmatch '^[0-9a-f]{64}\z') {
            throw ('sha256 invalido para ' + (Format-SafeShort $path))
        }
        $hashes[$path] = $hash
        $order.Add($path)
    }
    return @{ Order = $order; Hashes = $hashes; Files = $files }
}

# $true si el texto contiene __type (busqueda ordinal), tambien escrito con escapes de la forma backslash-u y
# cuatro hex ya resueltos. Lo usan Read-State y Read-LevelConfig.
function Test-TextHasTypeKey([string]$Text) {
    $unescaped = [regex]::Replace($Text, '\\u([0-9a-fA-F]{4})', [System.Text.RegularExpressions.MatchEvaluator]{
        param($hit)
        return [string][char][System.Convert]::ToInt32($hit.Groups[1].Value, 16)
    })
    return ($unescaped.IndexOf('__type', [System.StringComparison]::Ordinal) -ge 0)
}

# Lee y valida el estado previo (<Target>/synclayer-manifest.json), que es entrada no confiable.
# Esquema 1 (instalador de la Fase 1, copia del manifiesto): written = sha256 y level = 5 por archivo,
# porque aquel instalador escribia los bytes canonicos del origen. Esquema 2: ademas written (hash de
# lo escrito, 64 hex minuscula) y level (entero de 1 a 5) por archivo, con claves de lista cerrada.
# Cualquier otro schema, un JSON ilegible o un campo invalido lanza: el llamador lo trata como ausente
# (nunca como ACTUALIZAR). Devuelve @{ Order; Hashes; Written; Levels; Dest; Bytes }. Levels da el nivel anterior
# (linea Nivel anterior:); no interviene en la clasificacion. Esquema 3 (Fase 4): ademas dest por entrada, la
# ruta real de destino de ese rol (agents/<alias>.md si el rol tuvo alias). Reglas de dest: cadena, sin .. \ : ni
# / inicial, casa con $AllowedPattern, y si path es agents/... dest tambien (si no, dest = path); ningun dest
# repetido; un dest distinto de su path no es el path de otra entrada ni la ruta de ningun rol del manifiesto
# ($ManifestPaths, obligatorio: sin el la regla se desactivaria en silencio). En los esquemas 1 y 2 dest = path. Dest solo sirve para clasificar y para
# informar huerfanos: nunca para escribir ni borrar.
function Read-State([string]$FilePath, $ManifestPaths) {
    if ($null -eq $ManifestPaths) { throw 'falta la lista de rutas del manifiesto (ManifestPaths)' }
    # Lectura unica con tope sobre lo leido (no sobre una medida previa): se abre una vez, en solo lectura, y se
    # leen como maximo $StateMaxBytes mas uno. Mismo patron que Read-LevelConfig.
    try {
        $fs = [System.IO.File]::Open($FilePath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::Read)
    }
    catch {
        throw 'no se pudo abrir el archivo'
    }
    $buf = New-Object byte[] ($StateMaxBytes + 1)
    $count = 0
    try {
        while ($count -lt $buf.Length) {
            $got = $fs.Read($buf, $count, $buf.Length - $count)
            if ($got -le 0) { break }
            $count += $got
        }
    }
    catch {
        throw 'no se pudo leer el archivo'
    }
    finally {
        $fs.Dispose()
    }
    if ($count -gt $StateMaxBytes) { throw ('supera ' + $StateMaxBytes + ' bytes') }
    $bytes = New-Object byte[] $count
    [System.Array]::Copy($buf, $bytes, $count)
    $text = (New-Object System.Text.UTF8Encoding($false)).GetString($bytes).TrimStart([char]0xFEFF)
    # Mismo rechazo de __type que en la configuracion: el ConvertFrom-Json de 5.1 descarta esa clave antes de la
    # lista cerrada. Un estado legitimo (esquema 1 o 2) nunca la contiene.
    if (Test-TextHasTypeKey $text) { throw 'clave desconocida: __type' }
    try {
        $m = $text | ConvertFrom-Json
    }
    catch {
        throw 'JSON invalido (no se puede interpretar el archivo)'
    }
    $schema = Get-Prop $m 'schema'
    if (-not ($schema -is [int] -or $schema -is [long])) { throw 'schema no reconocido' }
    if ($schema -ne 1 -and $schema -ne 2 -and $schema -ne 3) { throw 'schema no reconocido' }
    if (-not (Test-OrdinalEqual (Get-Prop $m 'algorithm') 'sha256')) {
        throw 'algorithm debe ser sha256'
    }
    $entries = Get-ManifestEntries $m
    # Estado de PROYECTO (Fase 9, T1; Fase 11, T3, entrada no confiable): cada path debe ser agents/<rol>.md de un ROL DE COPIA
    # ($script:StrictProjectRoles: las rutas de las copias de este origen, calculadas antes de leer el estado), sin repetidos
    # (Get-ManifestEntries ya los rechaza). Decision del propietario (sub-decision de D43): un SUBCONJUNTO de los roles de copia vale (un
    # estado de un origen con menos agentes); un path que no es de copia (rol con guarda, fijo, inventado) hace el estado ausente. Solo
    # esquemas 2 y 3: el instalador de proyecto nunca escribio el esquema 1, asi que se rechaza. En el esquema 3, un dest distinto del
    # rol debe ser un alias que pase Get-AliasTableProblem contra TODOS los roles del origen ($ManifestPaths es el manifiesto completo,
    # no el subconjunto de copias). Motivo fijo: el llamador no muestra el motivo en este modo.
    if ($script:StrictProjectState) {
        if ($null -eq $script:StrictProjectRoles) { throw 'estado de proyecto no valido' }
        if ($schema -eq 1) { throw 'estado de proyecto no valido' }
        $copyRoleSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::Ordinal)
        foreach ($copyRel in $script:StrictProjectRoles) { [void]$copyRoleSet.Add([string]$copyRel) }
        # Defensa en profundidad: con los repetidos ya rechazados y cada path dentro del conjunto, no se alcanza; se deja por si cambia alguno.
        if ($entries.Order.Count -gt $copyRoleSet.Count) { throw 'estado de proyecto no valido' }
        foreach ($stateRel in $entries.Order) {
            if ($stateRel.Length -gt 74 -or $stateRel -cnotmatch '^agents/[a-z0-9_-]+\.md\z' -or -not $copyRoleSet.Contains([string]$stateRel)) { throw 'estado de proyecto no valido' }
        }
    }
    $written = @{}
    $levels = @{}
    # Tablas nuevas de la Fase 4: ordinales (un Hashtable de 5.1 compara con la cultura y sin distinguir mayusculas).
    $dests = New-Object 'System.Collections.Generic.Dictionary[string,string]' ([System.StringComparer]::Ordinal)
    # Claves de lista cerrada en la raiz (los tres esquemas) y, en el esquema 1, tambien por entrada.
    foreach ($p in $m.PSObject.Properties) {
        if (-not (Test-OrdinalIn @('schema', 'algorithm', 'eol', 'files') $p.Name)) {
            throw ('clave desconocida: ' + (Format-SafeShort $p.Name))
        }
    }
    if ($schema -eq 1) {
        foreach ($entry in $entries.Files) {
            foreach ($p in $entry.PSObject.Properties) {
                if (-not (Test-OrdinalIn @('path', 'sha256') $p.Name)) {
                    throw ('clave desconocida en una entrada: ' + (Format-SafeShort $p.Name))
                }
            }
        }
        foreach ($rel in $entries.Order) {
            $written[$rel] = $entries.Hashes[$rel]
            $levels[$rel] = 5
            $dests[$rel] = $rel
        }
    }
    else {
        if (-not (Test-OrdinalEqual (Get-Prop $m 'eol') 'lf')) { throw 'eol debe ser lf' }
        $entryKeys = @('path', 'sha256', 'written', 'level')
        if ($schema -eq 3) { $entryKeys = @('path', 'sha256', 'written', 'level', 'dest') }
        $seenDests = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::Ordinal)
        foreach ($entry in $entries.Files) {
            foreach ($p in $entry.PSObject.Properties) {
                if (-not (Test-OrdinalIn $entryKeys $p.Name)) {
                    throw ('clave desconocida en una entrada: ' + (Format-SafeShort $p.Name))
                }
            }
            $rel = [string](Get-Prop $entry 'path')
            $w = Get-Prop $entry 'written'
            $lv = Get-Prop $entry 'level'
            if (-not ($w -is [string]) -or $w -cnotmatch '^[0-9a-f]{64}\z') {
                throw ('written invalido para ' + (Format-SafeShort $rel))
            }
            if (-not (($lv -is [int] -or $lv -is [long]) -and $lv -ge 1 -and $lv -le 5)) {
                throw ('level invalido para ' + (Format-SafeShort $rel))
            }
            $written[$rel] = $w
            $levels[$rel] = [int]$lv
            if ($schema -eq 2) {
                $dests[$rel] = $rel
            }
            else {
                # Value directo, sin Get-Prop: la salida de una funcion desenrolla una lista de un elemento y un dest
                # de tipo lista pasaria por cadena.
                $destProp = Get-PropRaw $entry 'dest'
                if ($null -eq $destProp) { throw ('falta dest para ' + (Format-SafeShort $rel)) }
                $d = $destProp.Value
                if (-not ($d -is [string])) { throw ('dest invalido para ' + (Format-SafeShort $rel)) }
                if ($d.Contains('..') -or $d.Contains('\') -or $d.Contains(':') -or $d.StartsWith('/')) {
                    throw ('dest no permitido (absoluto, con .., \ o :): ' + (Format-SafeShort $d))
                }
                if ($d -cnotmatch $AllowedPattern) {
                    throw ('dest fuera de la lista permitida: ' + (Format-SafeShort $d))
                }
                # Un alias tiene hasta 64 caracteres: agents/ + 64 + .md = 74. Un dest mas largo no lo escribio este instalador.
                if ($d.Length -gt 74 -and -not (Test-OrdinalEqual $d $rel)) {
                    throw ('dest demasiado largo para ' + (Format-SafeShort $rel))
                }
                if ($rel.StartsWith('agents/', [System.StringComparison]::Ordinal)) {
                    if (-not $d.StartsWith('agents/', [System.StringComparison]::Ordinal)) {
                        throw ('dest fuera de agents/ para ' + (Format-SafeShort $rel))
                    }
                }
                elseif (-not (Test-OrdinalEqual $d $rel)) {
                    throw ('dest distinto de path en un archivo fijo: ' + (Format-SafeShort $rel))
                }
                if (-not $seenDests.Add($d)) { throw ('dest duplicado: ' + (Format-SafeShort $d)) }
                $dests[$rel] = $d
            }
        }
        if ($schema -eq 3) {
            # Conjuntos ordinales creados una vez: una busqueda por lista era cuadratica con miles de entradas.
            $entryPaths = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::Ordinal)
            foreach ($rel in $entries.Order) { [void]$entryPaths.Add($rel) }
            $manifestSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::Ordinal)
            foreach ($rel in $ManifestPaths) { [void]$manifestSet.Add([string]$rel) }
            foreach ($rel in $entries.Order) {
                $d = $dests[$rel]
                if (Test-OrdinalEqual $d $rel) { continue }
                if ($script:StrictProjectState) {
                    # Entrada no confiable: el dest debe ser un alias valido del rol (reservados, palabras YAML, dispositivos, nombres de
                    # rol y choque con cualquier ruta del manifiesto completo). Un alias valido de otro rol se tolera (igual que en el estado global).
                    $roleName = $rel.Substring(7, $rel.Length - 10)
                    $aliasName = $d.Substring(7, $d.Length - 10)
                    if ($null -ne (Get-AliasTableProblem @(@{ Key = $roleName; Value = $aliasName }) $ManifestPaths)) { throw 'estado de proyecto no valido' }
                }
                if ($entryPaths.Contains($d)) { throw ('dest igual al path de otra entrada: ' + (Format-SafeShort $d)) }
                if ($manifestSet.Contains($d)) {
                    throw ('el destino ' + (Format-SafeShort $d) + ' de ' + (Format-SafeShort $rel) +
                        ' es ahora un archivo del manifiesto; si el repositorio anadio un agente con el nombre de tu alias,' +
                        ' elige otro alias y repite con -Force')
                }
            }
        }
    }
    return @{ Order = $entries.Order; Hashes = $entries.Hashes; Written = $written; Levels = $levels; Dest = $dests; Bytes = $bytes }
}

# Texto no confiable para un mensaje: recortado a 40 caracteres y escapado (Format-Safe).
function Format-SafeShort([string]$Text) {
    if ($Text.Length -gt 40) { $Text = $Text.Substring(0, 40) + '...' }
    return Format-Safe $Text
}

# Lee y valida <Target>/synclayer-config.json (entrada no confiable) y devuelve el nivel (entero de 1 a 5;
# un objeto vacio es el nivel 5). Lectura unica: se abre una vez (solo lectura) y se leen como maximo
# $ConfigMaxBytes mas uno, asi el tope vale sobre lo leido y no sobre una medida previa. UTF-8 estricto, con
# o sin BOM. Raiz: un objeto. Claves: lista cerrada (level, aliases y plans_dir, las tres opcionales), comparadas
# de forma ordinal. level: entero de 1 a 5 (ni texto, ni decimal, ni bool, ni null). aliases (Fase 4): un objeto; la
# misma lectura deja sus pares clave/valor, sin validar, en $script:ConfigAliasPairs (el archivo no se abre otra
# vez) y Get-AliasTableProblem los valida. plans_dir (Fase 5): la misma lectura deja el valor crudo, sin validar, en
# $script:ConfigPlansPair (hashtable con la clave Value; $null si la clave no esta) y Get-PlansDirProblem lo valida.
# Lanza un motivo fijo y escapado: nunca el contenido del archivo ni
# el texto de .NET. El llamador comprueba antes que no sea carpeta ni punto de reanalisis.
function Read-LevelConfig([string]$FilePath, [switch]$LevelOnly) {
    $script:ConfigAliasPairs = New-Object System.Collections.Generic.List[object]
    $script:ConfigPlansPair = $null
    try {
        $fs = [System.IO.File]::Open($FilePath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::Read)
    }
    catch {
        throw 'no se pudo abrir el archivo (bloqueado, sin permiso o desaparecio)'
    }
    $buf = New-Object byte[] ($ConfigMaxBytes + 1)
    $count = 0
    try {
        while ($count -lt $buf.Length) {
            $got = $fs.Read($buf, $count, $buf.Length - $count)
            if ($got -le 0) { break }
            $count += $got
        }
    }
    catch {
        throw 'no se pudo leer el archivo'
    }
    finally {
        $fs.Dispose()
    }
    if ($count -gt $ConfigMaxBytes) { throw ('supera ' + $ConfigMaxBytes + ' bytes') }
    $bytes = New-Object byte[] $count
    [System.Array]::Copy($buf, $bytes, $count)
    try {
        $text = (New-Object System.Text.UTF8Encoding($false, $true)).GetString($bytes)
    }
    catch {
        throw 'JSON invalido (no es UTF-8)'
    }
    if ($text.Length -gt 0 -and [int]$text[0] -eq 0xFEFF) { $text = $text.Substring(1) }
    if ([string]::IsNullOrWhiteSpace($text)) { throw 'JSON invalido (archivo vacio)' }
    # El ConvertFrom-Json de 5.1 (JavaScriptSerializer) descarta en silencio la clave __type, tambien escrita
    # con escapes de la forma backslash-u y cuatro hex, antes de que se pueda comprobar la lista cerrada de
    # claves. Un archivo valido solo tiene las claves level, aliases y plans_dir: cualquier aparicion de __type (comparacion ordinal,
    # con esos escapes ya resueltos) se rechaza.
    if (Test-TextHasTypeKey $text) {
        throw 'clave desconocida: __type (el instalador puede ser anterior al archivo)'
    }
    try {
        $m = $text | ConvertFrom-Json
    }
    catch {
        throw 'JSON invalido'
    }
    # ConvertFrom-Json de 5.1 desenrolla una lista de un elemento: la raiz debe empezar por llave.
    if (-not ($text.TrimStart().StartsWith('{', [System.StringComparison]::Ordinal)) -or -not ($m -is [System.Management.Automation.PSCustomObject])) {
        throw 'debe ser un objeto'
    }
    foreach ($p in $m.PSObject.Properties) {
        # Fase 9 (T1): la configuracion de un proyecto solo admite level (motivos fijos, sin el nombre de la clave recibida).
        if ($LevelOnly -and ((Test-OrdinalEqual $p.Name 'aliases') -or (Test-OrdinalEqual $p.Name 'plans_dir'))) {
            throw 'aliases y plans_dir solo se configuran en la global'
        }
        if ($LevelOnly -and -not (Test-OrdinalEqual $p.Name 'level')) {
            throw 'clave no permitida: la configuracion de un proyecto solo admite level'
        }
        if (-not ((Test-OrdinalEqual $p.Name 'level') -or (Test-OrdinalEqual $p.Name 'aliases') -or (Test-OrdinalEqual $p.Name 'plans_dir'))) {
            throw ('clave desconocida: ' + (Format-SafeShort $p.Name) + ' (el instalador puede ser anterior al archivo)')
        }
    }
    $levelResult = 5
    $levelProp = Get-PropRaw $m 'level'
    if ($LevelOnly -and $null -eq $levelProp) { throw 'falta level en la configuracion del proyecto' }
    if ($null -ne $levelProp) {
        $lv = $levelProp.Value
        if (-not (($lv -is [int] -or $lv -is [long]) -and $lv -ge 1 -and $lv -le 5)) {
            throw 'level debe ser un entero de 1 a 5'
        }
        $levelResult = [int]$lv
    }
    $aliasesProp = Get-PropRaw $m 'aliases'
    if ($null -ne $aliasesProp) {
        $av = $aliasesProp.Value
        if (-not ($av -is [System.Management.Automation.PSCustomObject])) { throw 'aliases debe ser un objeto' }
        foreach ($ap in $av.PSObject.Properties) {
            $script:ConfigAliasPairs.Add(@{ Key = [string]$ap.Name; Value = $ap.Value })
        }
    }
    # plans_dir (Fase 5): solo se guarda el valor crudo (Get-PropRaw, tipo estricto: una lista de un elemento no es una
    # cadena); Get-PlansDirProblem decide si vale. Con la clave repetida gana la ultima (comportamiento de 5.1).
    $plansProp = Get-PropRaw $m 'plans_dir'
    if ($null -ne $plansProp) {
        $script:ConfigPlansPair = @{ Value = $plansProp.Value }
    }
    return $levelResult
}

# Alias de agentes (Fase 4, T2). Los pares vienen de la lectura unica de la configuracion (entrada no confiable).
# Find-AliasPair busca la clave de forma ordinal.
function Find-AliasPair($Pairs, [string]$Role) {
    foreach ($pair in $Pairs) {
        if (Test-OrdinalEqual $pair.Key $Role) { return $pair }
    }
    return $null
}

# Pares rol a alias de la tabla efectiva (alias distinto del rol), en el orden de $AliasRoles. Solo con una tabla
# ya validada.
function Get-AliasEffective($Pairs) {
    $list = New-Object System.Collections.Generic.List[object]
    foreach ($role in $AliasRoles) {
        $pair = Find-AliasPair $Pairs $role
        if ($null -ne $pair -and -not (Test-OrdinalEqual $pair.Value $role)) {
            $list.Add(@{ Role = $role; Alias = $pair.Value })
        }
    }
    return , $list
}

# Devuelve el motivo del primer problema de la tabla (texto fijo: nombra el rol, que es una clave de la lista
# cerrada, y nunca el valor del alias; una clave desconocida va por Format-SafeShort; un nombre anterior de
# $LegacyRoles da un motivo con los dos nombres por Format-Safe) o $null si es valida.
# Orden: claves; por cada rol, tipo y V1 a V4; sobre la tabla efectiva V5 y V7; V6; V8 (si se pasan las rutas del
# manifiesto). Comparaciones ordinales y expresiones sin IgnoreCase.
function Get-AliasTableProblem($Pairs, $ManifestPaths) {
    foreach ($pair in $Pairs) {
        if (-not (Test-OrdinalIn $AliasRoles $pair.Key)) {
            # Un nombre anterior (Fase 6): motivo fijo con los dos nombres de la lista cerrada, nunca el valor.
            $legacyNew = Get-LegacyNewName $pair.Key
            if ($null -ne $legacyNew) {
                return ('el rol ' + (Format-Safe ([string]$pair.Key)) + ' ahora se llama ' + (Format-Safe $legacyNew) + ': cambia la clave en aliases')
            }
            return ('rol desconocido en aliases: ' + (Format-SafeShort ([string]$pair.Key)))
        }
    }
    $opts = [System.Text.RegularExpressions.RegexOptions]::CultureInvariant
    foreach ($role in $AliasRoles) {
        $pair = Find-AliasPair $Pairs $role
        if ($null -eq $pair) { continue }
        $value = $pair.Value
        if (-not ($value -is [string])) { return ('el alias de ' + $role + ' debe ser texto') }
        if (-not [regex]::IsMatch($value, '^[a-z][a-z0-9_-]{0,63}\z', $opts)) {
            return ('el alias de ' + $role + ' solo admite a-z, 0-9, _ y -, empieza por letra y tiene hasta 64 caracteres')
        }
        if (Test-OrdinalIn $YamlWords $value) { return ('el alias de ' + $role + ' es una palabra reservada de YAML') }
        if (-not [regex]::IsMatch('agents/' + $value + '.md', $AllowedPattern, $opts)) {
            return ('el alias de ' + $role + ' es un nombre reservado de Windows')
        }
        if (Test-OrdinalIn $ReservedAliases $value) {
            return ('el alias de ' + $role + ' es el nombre de un agente integrado de Claude Code')
        }
    }
    $effective = Get-AliasEffective $Pairs
    foreach ($item in $effective) {
        if (Test-OrdinalIn $AliasRoles $item.Alias) {
            return ('el alias de ' + $item.Role + ' es el nombre de otro agente de SyncLayer')
        }
        foreach ($token in $item.Alias.Split('-')) {
            if (Test-OrdinalIn $AliasRoles $token) {
                return ('el alias de ' + $item.Role + ' contiene el nombre de un agente de SyncLayer')
            }
        }
    }
    $seen = New-Object 'System.Collections.Generic.Dictionary[string,string]' ([System.StringComparer]::Ordinal)
    foreach ($item in $effective) {
        if ($seen.ContainsKey($item.Alias)) { return ($seen[$item.Alias] + ' y ' + $item.Role + ' tienen el mismo alias') }
        $seen[$item.Alias] = $item.Role
    }
    if ($null -ne $ManifestPaths) {
        $taken = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::Ordinal)
        foreach ($path in $ManifestPaths) { [void]$taken.Add([string]$path) }
        # V8 completa (enmienda E2): el destino de TODA alias efectiva se compara con TODAS las rutas del manifiesto,
        # este o no el archivo del rol de origen en el manifiesto.
        foreach ($item in $effective) {
            if ($taken.Contains('agents/' + $item.Alias + '.md')) {
                return ('el alias de ' + $item.Role + ' coincide con otro archivo del manifiesto')
            }
        }
    }
    return $null
}

# Motivo del primer problema de la tabla de rutas de destino ($DestRel: rol a ruta) o $null si es valida. Nombra el
# rol (ruta del manifiesto) y un motivo fijo, nunca la ruta de destino. Las mismas reglas que Read-State aplica a dest
# (D1 a D7), para que el estado que se escribe se relea como valido: cadena sin .. \ : ni / inicial, dentro de
# $AllowedPattern, hasta 74 caracteres si difiere del rol, bajo agents/ si el rol es un agente (si no, igual al rol),
# sin repetidos y, si difiere del rol, que no sea la ruta de ningun archivo del manifiesto.
function Get-DestRelProblem($DestRel, $ManifestPaths) {
    $manifestSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::Ordinal)
    foreach ($rel in $ManifestPaths) { [void]$manifestSet.Add([string]$rel) }
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::Ordinal)
    foreach ($rel in $ManifestPaths) {
        $who = Format-SafeShort ([string]$rel)
        if (-not $DestRel.ContainsKey($rel)) { return ($who + ' falta en la tabla') }
        $d = $DestRel[$rel]
        if (-not ($d -is [string])) { return ($who + ' no es texto') }
        if ($d.Contains('..') -or $d.Contains('\') -or $d.Contains(':') -or $d.StartsWith('/')) { return ($who + ' no es una ruta relativa permitida') }
        if ($d -cnotmatch $AllowedPattern) { return ($who + ' esta fuera de la lista permitida') }
        $same = Test-OrdinalEqual $d $rel
        if (-not $same -and $d.Length -gt 74) { return ($who + ' es demasiado larga') }
        if ($rel.StartsWith('agents/', [System.StringComparison]::Ordinal)) {
            if (-not $d.StartsWith('agents/', [System.StringComparison]::Ordinal)) { return ($who + ' sale de agents/') }
        }
        elseif (-not $same) { return ($who + ' cambia en un archivo fijo') }
        if (-not $seen.Add($d)) { return ($who + ' repite la de otro rol') }
        if (-not $same -and $manifestSet.Contains($d)) { return ($who + ' coincide con un archivo del manifiesto') }
    }
    return $null
}

# Carpeta de planes (Fase 5, T2). Funcion pura, sin E/S: devuelve el motivo del primer problema de plans_dir (texto
# fijo, nunca el valor) o $null si es valido. L1 es una cadena; L2 y L3 la forma (de una a cuatro carpetas en
# minuscula, hasta 64 caracteres; $PlansDirPattern ya excluye ".." y "\", ":", espacios, comillas y no ASCII); L4 ningun
# segmento es un nombre de dispositivo de Windows (la misma regex que el alias: $AllowedPattern); L5 ningun trozo de
# un segmento, partido por guion, es un nombre de $AliasRoles. Comparaciones ordinales, sin IgnoreCase. El valor es
# texto que se mostrara y se insertara en textos (T3): el instalador no lo usa como ruta.
function Get-PlansDirProblem($Value) {
    if (-not ($Value -is [string])) { return 'plans_dir debe ser texto' }
    $opts = [System.Text.RegularExpressions.RegexOptions]::CultureInvariant
    if ($Value.Length -gt $PlansDirMaxLength -or -not [regex]::IsMatch($Value, $PlansDirPattern, $opts)) {
        return 'plans_dir solo admite de 1 a 4 carpetas separadas por /, en minusculas (a-z, 0-9, _ y -; cada una empieza por letra o digito y tiene hasta 32 caracteres) y hasta 64 caracteres en total'
    }
    $segments = $Value.Split('/')
    foreach ($segment in $segments) {
        if (-not [regex]::IsMatch('agents/' + $segment + '.md', $AllowedPattern, $opts)) {
            return 'plans_dir contiene un nombre reservado de Windows'
        }
    }
    foreach ($segment in $segments) {
        foreach ($token in $segment.Split('-')) {
            if (Test-OrdinalIn $AliasRoles $token) { return 'plans_dir contiene el nombre de un agente de SyncLayer' }
        }
    }
    return $null
}

# Bytes del estado con esquema 2 (o 3, ver abajo): ASCII, LF, sangria de dos espacios y salto final. Coinciden byte a
# byte con json.dumps(obj, indent=2, ensure_ascii=True) + LF de Python con este orden de claves
# (ConvertTo-Json de 5.1 da otro formato). Las rutas son [A-Za-z0-9_/.-] por AllowedPattern (hay mayusculas en SKILL.md): no se escapa nada.
# Funcion pura de manifiesto, hashes escritos, nivel y rutas de destino: reinstalar sin cambios no reescribe el
# estado. Con la identidad ($DestRel igual al rol en todas las entradas) escribe el esquema 2 de siempre; si algun
# destino difiere del rol, el esquema 3: la misma entrada mas dest en TODAS (igual a path en las que no tienen alias).
function ConvertTo-StateBytes($Manifest, [hashtable]$OutHashes, [int]$Level, $DestRel) {
    $lf = "`n"
    $schema3 = $false
    foreach ($rel in $Manifest.Order) {
        if (-not (Test-OrdinalEqual $DestRel[$rel] $rel)) { $schema3 = $true }
    }
    $schemaNumber = '2'
    if ($schema3) { $schemaNumber = '3' }
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append('{' + $lf)
    [void]$sb.Append('  "schema": ' + $schemaNumber + ',' + $lf)
    [void]$sb.Append('  "algorithm": "sha256",' + $lf)
    [void]$sb.Append('  "eol": "lf",' + $lf)
    [void]$sb.Append('  "files": [' + $lf)
    $last = $Manifest.Order.Count - 1
    for ($i = 0; $i -le $last; $i++) {
        $rel = $Manifest.Order[$i]
        [void]$sb.Append('    {' + $lf)
        [void]$sb.Append('      "path": "' + $rel + '",' + $lf)
        [void]$sb.Append('      "sha256": "' + $Manifest.Hashes[$rel] + '",' + $lf)
        [void]$sb.Append('      "written": "' + $OutHashes[$rel] + '",' + $lf)
        $levelText = $Level.ToString([System.Globalization.CultureInfo]::InvariantCulture)
        if ($schema3) {
            [void]$sb.Append('      "level": ' + $levelText + ',' + $lf)
            [void]$sb.Append('      "dest": "' + $DestRel[$rel] + '"' + $lf)
        }
        else {
            [void]$sb.Append('      "level": ' + $levelText + $lf)
        }
        if ($i -lt $last) { [void]$sb.Append('    },' + $lf) } else { [void]$sb.Append('    }' + $lf) }
    }
    [void]$sb.Append('  ]' + $lf)
    [void]$sb.Append('}' + $lf)
    return , [System.Text.Encoding]::ASCII.GetBytes($sb.ToString())
}

# Origen valido del puntero (Fase 8, T3): definicion de este instalador, la parte de TEXTO (el disco lo mira
# Get-SourceDiskProblem, Fase 11 T2: unidad fija y sin reanalisis, como el lanzador). Esta funcion exige: unidad local con letra y barra invertida (lo que ya deja fuera UNC, \\?\ y //), no de red (si la consulta
# del tipo de unidad falla, no se rechaza), sin caracteres de control (C0, DEL y C1) ni de la categoria Unicode Format (bidi,
# ancho cero, guion blando) y sin componentes que terminen en punto o espacio. Desde la Fase 11 (T1) rechaza ademas todo
# texto que rechaza _text_reason del lanzador: Co, Cn, Zl, Zp, sustitutos sueltos, los veinte Cf de _STRICT_CF, selectores de
# variante, U+034F, U+180B a U+180D y U+180F, los reservados de nombres de Windows y dos puntos tras la unidad (Cn sale de las tablas de .NET: mas estricto que
# Python, limite D38). Autocontenida (las pruebas la extraen sola); salvo la consulta de DriveInfo no hace E/S; devuelve $null si es valida o
# el mensaje fijo de error (nunca la ruta).
function Get-SourceProblem([string]$Path) {
    $fixed = 'error: la carpeta de install.ps1 no es una ruta local valida (unidad local con letra; sin caracteres de control, de formato, de uso privado ni no asignados; sin separadores de linea o parrafo, sustitutos sueltos ni selectores de variante; sin los caracteres reservados de nombres de Windows (menor, mayor, comilla doble, barra vertical, interrogacion, asterisco); sin dos puntos despues de la unidad; sin componentes que terminen en punto o espacio). Ejecuta install.ps1 desde la ruta real del clon, en un disco fijo. No se escribio nada.'
    if ([string]::IsNullOrEmpty($Path)) { return $fixed }
    if (-not [regex]::IsMatch($Path, '^[A-Za-z]:\\')) { return $fixed }
    # Los veinte Cf que las tablas Unicode de .NET (5.1) pueden no clasificar como Format: se rechazan por punto de codigo.
    # <, >, comilla doble, barra vertical, signo de interrogacion y asterisco (reservados en nombres de Windows).
    $badChars = @(60, 62, 34, 124, 63, 42)
    $strictCf = @(0x890, 0x891, 0x8E2, 0x110CD) + @(0x13430..0x1343F)
    # .NET itera por unidad UTF-16: un par sustituto valido es UN punto de codigo (se mira entero y se avanzan dos unidades);
    # un sustituto sin pareja da la categoria Surrogate y se rechaza.
    $i = 0
    while ($i -lt $Path.Length) {
        $cp = [int]$Path[$i]
        $step = 1
        if ([char]::IsHighSurrogate($Path, $i) -and ($i + 1) -lt $Path.Length -and [char]::IsLowSurrogate($Path, $i + 1)) {
            $cp = [char]::ConvertToUtf32($Path, $i)
            $step = 2
        }
        $cat = [System.Globalization.CharUnicodeInfo]::GetUnicodeCategory($Path, $i)
        if ($cp -lt 32 -or ($cp -ge 127 -and $cp -le 159)) { return $fixed }
        if ($cat -eq [System.Globalization.UnicodeCategory]::Format) { return $fixed }
        if ($strictCf -contains $cp) { return $fixed }
        if ($cat -eq [System.Globalization.UnicodeCategory]::Surrogate) { return $fixed }
        if ($cat -eq [System.Globalization.UnicodeCategory]::PrivateUse) { return $fixed }
        if ($cat -eq [System.Globalization.UnicodeCategory]::OtherNotAssigned) { return $fixed }
        if ($cat -eq [System.Globalization.UnicodeCategory]::LineSeparator -or $cat -eq [System.Globalization.UnicodeCategory]::ParagraphSeparator) { return $fixed }
        if ($cp -eq 0x34F -or ($cp -ge 0x180B -and $cp -le 0x180D) -or $cp -eq 0x180F) { return $fixed }
        if (($cp -ge 0xFE00 -and $cp -le 0xFE0F) -or ($cp -ge 0xE0100 -and $cp -le 0xE01EF)) { return $fixed }
        if ($badChars -contains $cp) { return $fixed }
        if ($i -ge 2 -and $cp -eq 58) { return $fixed }
        $i += $step
    }
    foreach ($part in $Path.Split(@([char]92, [char]47))) {
        if ($part.Length -gt 0 -and ($part.EndsWith('.', [System.StringComparison]::Ordinal) -or $part.EndsWith(' ', [System.StringComparison]::Ordinal))) { return $fixed }
    }
    try {
        if ((New-Object System.IO.DriveInfo $Path.Substring(0, 3)).DriveType -eq [System.IO.DriveType]::Network) { return $fixed }
    }
    catch {
        # sin respuesta de la consulta: no se rechaza
    }
    return $null
}

# Bytes del puntero al clon (Fase 8, T3, 3.4 del plan): {"schema": 1, "source": <ruta>} en ASCII, LF, sangria de dos
# espacios y salto final. Coinciden byte a byte con json.dumps(obj, indent=2, ensure_ascii=True) + LF de Python: la comilla
# y la barra invertida van con barra, \b \t \n \f \r con su letra, y todo lo que no sea ASCII imprimible (0x20 a 0x7E, DEL
# incluido) como \u + 4 hex en minuscula (los pares sustitutos salen como dos escapes, porque .NET itera por unidad UTF-16).
# Funcion pura de la ruta (sin E/S) y con autocomprobacion: decodifica su propia salida y la compara con la entrada. Lanza
# ante una ruta vacia o si la autocomprobacion falla; el motivo es fijo y nunca lleva la ruta.
function ConvertTo-SourceBytes([string]$Source) {
    if ([string]::IsNullOrEmpty($Source)) { throw 'la ruta de origen esta vacia' }
    $bs = [string][char]92
    $esc = New-Object System.Text.StringBuilder
    foreach ($ch in $Source.ToCharArray()) {
        $code = [int]$ch
        if ($code -eq 34) { [void]$esc.Append($bs + '"') }
        elseif ($code -eq 92) { [void]$esc.Append($bs + $bs) }
        elseif ($code -eq 8) { [void]$esc.Append($bs + 'b') }
        elseif ($code -eq 9) { [void]$esc.Append($bs + 't') }
        elseif ($code -eq 10) { [void]$esc.Append($bs + 'n') }
        elseif ($code -eq 12) { [void]$esc.Append($bs + 'f') }
        elseif ($code -eq 13) { [void]$esc.Append($bs + 'r') }
        elseif ($code -ge 32 -and $code -le 126) { [void]$esc.Append($ch) }
        else { [void]$esc.Append($bs + 'u' + $code.ToString('x4', [System.Globalization.CultureInfo]::InvariantCulture)) }
    }
    $escaped = $esc.ToString()
    $lf = "`n"
    $text = '{' + $lf + '  "schema": 1,' + $lf + '  "source": "' + $escaped + '"' + $lf + '}' + $lf
    # Autocomprobacion: solo ASCII imprimible y LF, y la decodificacion del valor devuelve la entrada.
    foreach ($ch in $text.ToCharArray()) {
        $code = [int]$ch
        if ($code -ne 10 -and ($code -lt 32 -or $code -gt 126)) { throw 'autocomprobacion: el puntero no es ASCII' }
    }
    $back = New-Object System.Text.StringBuilder
    $i = 0
    while ($i -lt $escaped.Length) {
        $c = $escaped[$i]
        if ([int]$c -eq 34) { throw 'autocomprobacion: comilla sin escapar en el puntero' }
        if ([int]$c -ne 92) { [void]$back.Append($c); $i++; continue }
        $n = [string]$escaped[$i + 1]
        if ($n -ceq '"') { [void]$back.Append([char]34); $i += 2 }
        elseif ($n -ceq $bs) { [void]$back.Append([char]92); $i += 2 }
        elseif ($n -ceq 'b') { [void]$back.Append([char]8); $i += 2 }
        elseif ($n -ceq 't') { [void]$back.Append([char]9); $i += 2 }
        elseif ($n -ceq 'n') { [void]$back.Append([char]10); $i += 2 }
        elseif ($n -ceq 'f') { [void]$back.Append([char]12); $i += 2 }
        elseif ($n -ceq 'r') { [void]$back.Append([char]13); $i += 2 }
        elseif ($n -ceq 'u') {
            [void]$back.Append([char][System.Convert]::ToInt32($escaped.Substring($i + 2, 4), 16)); $i += 6
        }
        else { throw 'autocomprobacion: escape desconocido en el puntero' }
    }
    if (-not [string]::Equals($back.ToString(), $Source, [System.StringComparison]::Ordinal)) {
        throw 'autocomprobacion: el puntero no devuelve la ruta de origen'
    }
    return , [System.Text.Encoding]::ASCII.GetBytes($text)
}

# Celda (modelo, esfuerzo) de $LevelRows para un nivel de 1 a 4 y un agente de $LevelAgents. Lanza si no
# esta (la tabla ya se valido al arrancar: no deberia pasar).
function Get-LevelCell([int]$Level, [string]$Agent) {
    foreach ($row in $LevelRows) {
        $parts = ([string]$row).Split('|')
        if ((Test-OrdinalEqual $parts[0] ([string]$Level)) -and (Test-OrdinalEqual $parts[1] $Agent)) {
            return @{ Model = $parts[2]; Effort = $parts[3] }
        }
    }
    throw 'no hay celda en la tabla de niveles'
}

# Renderizado del frontmatter (Fase 3, 3.3 del plan): funcion PURA, sin E/S. Entrada: los bytes canonicos
# de un agente ya verificados contra el manifiesto (Paso 2) y una celda de $LevelRows. Salida: los bytes a
# escribir. Solo toca la linea model: y la linea effort: del frontmatter (columna 0, comparacion ordinal);
# todo lo demas pasa igual. Un effort de - no toca el esfuerzo (una effort: del origen se conserva). Lanza
# (falla cerrada) ante cualquiera de estas anomalias, todas sobre un origen que el manifiesto da por bueno:
#  - modelo o esfuerzo fuera de las listas cerradas;
#  - primera linea distinta de tres guiones, o frontmatter sin cierre (el cierre es la primera linea de tres
#    guiones exactos);
#  - regla 1: algun caracter del frontmatter fuera de ASCII imprimible (0x20 a 0x7E);
#  - regla 2: alguna linea sin sangria que no tiene la forma clave: seguida de espacio o de fin de linea (esto
#    cubre las lineas de tres guiones con texto o con espacios, las lineas de tres puntos y las claves raras);
#  - regla 3: algun valor de primer nivel que empieza por un indicador YAML (comillas, corchete, llave, barra,
#    mayor, ampersand, asterisco, exclamacion, porcentaje, arroba, acento grave);
#  - model: ausente, repetido o sin la forma simple (letras, digitos, punto, guion), y effort: repetido o sin
#    la forma simple (letras minusculas);
#  - la linea siguiente a model: o a effort: no es el cierre ni empieza por una letra (continuacion);
#  - alguna linea con sangria entre la linea 1 y la mayor de model: y effort: (hueco envolvente);
#  - autocomprobacion del resultado: mismo cierre, una sola linea model:, effort: solo si la celda lo pide,
#    todas las demas lineas identicas, y ninguna clave de primer nivel repetida o distinta.
# La proteccion del bloque hooks: son las reglas de forma, la comparacion linea a linea y el rechazo de
# claves repetidas; la comparacion de conjuntos de claves es defensa en profundidad.
function ConvertTo-LevelBytes([byte[]]$Canon, [string]$Model, [string]$Effort) {
    if (-not (Test-OrdinalIn $AllowedModels $Model)) { throw 'modelo fuera de la lista cerrada' }
    if (-not (Test-OrdinalIn $AllowedEfforts $Effort)) { throw 'esfuerzo fuera de la lista cerrada' }
    $ord = [System.StringComparison]::Ordinal
    $latin1 = [System.Text.Encoding]::GetEncoding(28591)
    $lines = $latin1.GetString($Canon).Split([char]10)
    if ($lines.Count -lt 2 -or -not [string]::Equals($lines[0], '---', $ord)) { throw 'la primera linea no es ---' }
    $close = -1
    for ($i = 1; $i -lt $lines.Count; $i++) {
        if ([string]::Equals($lines[$i], '---', $ord)) { $close = $i; break }
    }
    if ($close -lt 0) { throw 'frontmatter sin cierre' }
    # Falla cerrada ante un origen que el manifiesto no distingue de uno honesto (las tres reglas miran solo las
    # lineas entre los dos ---). Regla 1: nada fuera de 0x20 a 0x7E (sin retorno de carro, tabulador, NEL, U+2028,
    # NBSP, BOM interior...); el texto se decodifica en ISO-8859-1, asi que cualquier byte alto es un caracter alto.
    for ($i = 1; $i -lt $close; $i++) {
        if ($lines[$i] -cmatch '[^\x20-\x7e]') {
            throw 'el frontmatter tiene un caracter fuera de ASCII imprimible (retorno de carro, tabulador, NEL u otro)'
        }
    }
    # Regla 2: toda linea sin sangria tiene la forma clave: seguida de espacio o de fin de linea (rechaza
    # hooks : x, claves con comillas, listas con guion, llaves, lineas --- con texto y lineas ...). Las lineas con
    # sangria siguen siendo parte del bloque de la clave anterior.
    for ($i = 1; $i -lt $close; $i++) {
        if (-not $lines[$i].StartsWith(' ', $ord) -and $lines[$i] -cnotmatch '^[A-Za-z][A-Za-z0-9_-]{0,}:( |\z)') {
            throw 'una linea del primer nivel del frontmatter no tiene la forma clave: valor'
        }
    }
    # Regla 3: ningun valor de primer nivel empieza por un indicador YAML (comillas, corchete, llave, barra, mayor,
    # ampersand, asterisco, exclamacion, porcentaje, arroba o acento grave). El caracter de asterisco no se escribe
    # literal en este archivo: se construye con [char]42.
    $indicators = '"''\[{|>&' + [string][char]42 + '!%@`'
    $indicatorPattern = '^[A-Za-z][A-Za-z0-9_-]{0,}: {1,}[' + $indicators + ']'
    for ($i = 1; $i -lt $close; $i++) {
        if ($lines[$i] -cmatch $indicatorPattern) {
            throw 'un valor de primer nivel del frontmatter empieza por un indicador YAML'
        }
    }
    $modelIdx = New-Object System.Collections.Generic.List[int]
    $effortIdx = New-Object System.Collections.Generic.List[int]
    for ($i = 1; $i -lt $close; $i++) {
        if ($lines[$i].StartsWith('model:', $ord)) { $modelIdx.Add($i) }
        if ($lines[$i].StartsWith('effort:', $ord)) { $effortIdx.Add($i) }
    }
    if ($modelIdx.Count -ne 1) { throw 'debe haber exactamente una linea model: en el frontmatter' }
    if ($effortIdx.Count -gt 1) { throw 'hay mas de una linea effort: en el frontmatter' }
    # Forma simple de las dos lineas (sin comentario, comillas, anclas, bloques ni valor vacio) y sin
    # continuacion en la linea siguiente: asi sustituir una sola linea no deja texto suelto de un valor YAML.
    if ($lines[$modelIdx[0]] -cnotmatch '^model: [A-Za-z0-9][A-Za-z0-9._-]{0,}\z') {
        throw 'la linea model: del origen no tiene la forma esperada'
    }
    if ($effortIdx.Count -eq 1 -and $lines[$effortIdx[0]] -cnotmatch '^effort: [a-z]+\z') {
        throw 'la linea effort: del origen no tiene la forma esperada'
    }
    $nextChecks = New-Object System.Collections.Generic.List[int]
    $nextChecks.Add($modelIdx[0])
    if ($effortIdx.Count -eq 1) { $nextChecks.Add($effortIdx[0]) }
    foreach ($ix in $nextChecks) {
        $nextLine = $lines[$ix + 1]
        if (-not ([string]::Equals($nextLine, '---', $ord) -or $nextLine -cmatch '^[A-Za-z]')) {
            throw 'una linea model: o effort: del origen tiene continuacion en la linea siguiente'
        }
    }
    # Hueco envolvente: una linea con sangria antes de model: o de effort: (desde la 1 hasta la mayor de las dos)
    # podria ser la continuacion de un valor abierto (comilla, corchete, llave) que esa linea cierra, y sustituirla
    # dejaria YAML distinto. Se rechaza cualquier sangria ahi; despues de ambas se permite (el bloque hooks: va despues).
    $lastKey = $modelIdx[0]
    if ($effortIdx.Count -eq 1 -and $effortIdx[0] -gt $lastKey) { $lastKey = $effortIdx[0] }
    for ($i = 1; $i -lt $lastKey; $i++) {
        if ($lines[$i].StartsWith(' ', $ord)) {
            throw 'hay una linea con sangria antes de la linea model: o effort: del frontmatter'
        }
    }
    $out = New-Object System.Collections.Generic.List[string]
    $out.AddRange([string[]]$lines)
    $mi = $modelIdx[0]
    $out[$mi] = 'model: ' + $Model
    $inserted = $false
    if (-not (Test-OrdinalEqual $Effort '-')) {
        if ($effortIdx.Count -eq 1) {
            $out[$effortIdx[0]] = 'effort: ' + $Effort
        }
        else {
            $out.Insert($mi + 1, 'effort: ' + $Effort)
            $inserted = $true
        }
    }
    $result = $latin1.GetBytes([string]::Join([string][char]10, $out.ToArray()))

    # Autocomprobacion: se vuelve a leer el resultado y se compara con la entrada.
    $chk = $latin1.GetString($result).Split([char]10)
    if (-not [string]::Equals($chk[0], '---', $ord)) { throw 'autocomprobacion: cambio la primera linea' }
    $chkClose = -1
    for ($i = 1; $i -lt $chk.Count; $i++) {
        if ([string]::Equals($chk[$i], '---', $ord)) { $chkClose = $i; break }
    }
    $expectClose = $close
    if ($inserted) { $expectClose = $close + 1 }
    if ($chkClose -ne $expectClose) { throw 'autocomprobacion: cambio el cierre del frontmatter' }
    $chkModel = New-Object System.Collections.Generic.List[int]
    $chkEffort = New-Object System.Collections.Generic.List[int]
    for ($i = 1; $i -lt $chkClose; $i++) {
        if ($chk[$i].StartsWith('model:', $ord)) { $chkModel.Add($i) }
        if ($chk[$i].StartsWith('effort:', $ord)) { $chkEffort.Add($i) }
    }
    if ($chkModel.Count -ne 1 -or -not [string]::Equals($chk[$chkModel[0]], ('model: ' + $Model), $ord)) {
        throw 'autocomprobacion: la linea model: no es la esperada'
    }
    if (Test-OrdinalEqual $Effort '-') {
        if ($chkEffort.Count -ne $effortIdx.Count) { throw 'autocomprobacion: cambio la cantidad de lineas effort:' }
        if ($effortIdx.Count -eq 1 -and -not [string]::Equals($chk[$chkEffort[0]], $lines[$effortIdx[0]], $ord)) {
            throw 'autocomprobacion: cambio la linea effort: del origen'
        }
    }
    elseif ($chkEffort.Count -ne 1 -or -not [string]::Equals($chk[$chkEffort[0]], ('effort: ' + $Effort), $ord)) {
        throw 'autocomprobacion: la linea effort: no es la esperada'
    }
    $restIn = New-Object System.Collections.Generic.List[string]
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($i -ne $mi -and -not $effortIdx.Contains($i)) { $restIn.Add($lines[$i]) }
    }
    $restOut = New-Object System.Collections.Generic.List[string]
    for ($i = 0; $i -lt $chk.Count; $i++) {
        if ($i -ne $chkModel[0] -and -not $chkEffort.Contains($i)) { $restOut.Add($chk[$i]) }
    }
    if ($restIn.Count -ne $restOut.Count) { throw 'autocomprobacion: cambio la cantidad de lineas' }
    for ($i = 0; $i -lt $restIn.Count; $i++) {
        if (-not [string]::Equals($restIn[$i], $restOut[$i], $ord)) { throw 'autocomprobacion: cambio una linea distinta de model: y effort:' }
    }
    # Estructural: ninguna clave de primer nivel se repite en la salida (esto si frena un segundo hooks:). La
    # igualdad del conjunto de claves con el de la entrada mas, como mucho, effort es REDUNDANTE con las reglas de
    # forma y la comparacion linea a linea de arriba: se deja como defensa en profundidad, no como la proteccion
    # de hooks:.
    $keyPattern = '^([A-Za-z_][A-Za-z0-9_-]{0,}):'
    $keysIn = New-Object System.Collections.Generic.HashSet[string]
    for ($i = 1; $i -lt $close; $i++) {
        $km = [regex]::Match($lines[$i], $keyPattern)
        if ($km.Success) { [void]$keysIn.Add($km.Groups[1].Value) }
    }
    if (-not (Test-OrdinalEqual $Effort '-')) { [void]$keysIn.Add('effort') }
    $keysOut = New-Object System.Collections.Generic.HashSet[string]
    for ($i = 1; $i -lt $chkClose; $i++) {
        $km = [regex]::Match($chk[$i], $keyPattern)
        if ($km.Success -and -not $keysOut.Add($km.Groups[1].Value)) {
            throw 'autocomprobacion: clave de primer nivel repetida en la salida'
        }
    }
    if (-not $keysOut.SetEquals($keysIn)) { throw 'autocomprobacion: cambio el conjunto de claves de primer nivel' }
    return , $result
}

# Catalogo por nivel (Fase 8, T4, 3.8 del plan): funcion PURA, sin E/S. Entrada: los bytes canonicos de rules/agentes.md (Kind rules)
# o de docs/agentes.md (Kind guide), ya verificados contra el manifiesto, ANTES de los alias (la fila se localiza por rol), y un nivel
# de 1 a 4. Entre los comentarios <!-- catalogo:inicio --> y <!-- catalogo:fin --> (una pareja, cada uno en su propia linea) busca,
# para cada uno de los seis roles de $CatalogOrigin, exactamente una fila de tabla cuyo primer campo es el rol (entre acentos graves
# en rules; en MAYUSCULAS en guide) y cambia su tercer campo (el modelo; con acentos graves en guide) del modelo del origen por el de
# la celda del nivel en $LevelRows. Fuera de esas filas no se toca ningun byte. Decodifica en ISO-8859-1 (un byte, un caracter).
# Lanza (falla cerrada; el llamador lo convierte en exit 1 antes de escribir) con un motivo fijo, sin eco del contenido:
#  - marcadores ausentes o repetidos; marcadores en desorden;
#  - fila ausente o repetida para un rol; fila sin exactamente cuatro campos; celda de modelo que no es la del origen.
# Autocomprobacion del resultado releido: mismo numero de lineas, mismos marcadores, solo cambiaron filas de los seis roles y solo su
# tercer campo, y cada una de las seis filas dice el modelo del nivel.
function ConvertTo-LevelCatalogBytes([byte[]]$Bytes, [string]$Kind, [int]$Level) {
    $ord = [System.StringComparison]::Ordinal
    $latin1 = [System.Text.Encoding]::GetEncoding(28591)
    $lf = [string][char]10
    $isRules = Test-OrdinalEqual $Kind 'rules'
    if (-not ($isRules -or (Test-OrdinalEqual $Kind 'guide'))) { throw 'tipo de archivo desconocido' }
    if ($Level -lt 1 -or $Level -gt 4) { throw 'nivel fuera de 1 a 4' }
    $markBegin = '<!-- catalogo:inicio -->'
    $markEnd = '<!-- catalogo:fin -->'
    $lines = $latin1.GetString($Bytes).Split([char]10)
    $beginAt = New-Object System.Collections.Generic.List[int]
    $endAt = New-Object System.Collections.Generic.List[int]
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ([string]::Equals($lines[$i], $markBegin, $ord)) { $beginAt.Add($i) }
        if ([string]::Equals($lines[$i], $markEnd, $ord)) { $endAt.Add($i) }
    }
    if ($beginAt.Count -ne 1 -or $endAt.Count -ne 1) { throw 'marcadores del catalogo ausentes o repetidos' }
    if ($endAt[0] -le $beginAt[0]) { throw 'marcadores del catalogo en desorden' }
    $firstRow = $beginAt[0] + 1
    $lastRow = $endAt[0] - 1
    $out = $lines.Clone()
    $changed = New-Object System.Collections.Generic.List[int]
    foreach ($pair in $CatalogOrigin) {
        $pairParts = ([string]$pair).Split('|')
        $role = $pairParts[0]
        $originModel = $pairParts[1]
        $name = $role.ToUpperInvariant()
        $originCell = ' ' + $originModel + ' '
        $cell = Get-LevelCell $Level $role
        $targetCell = ' ' + $cell.Model + ' '
        if ($isRules) {
            $name = '`' + $role + '`'
        }
        else {
            $originCell = ' `' + $originModel + '` '
            $targetCell = ' `' + $cell.Model + '` '
        }
        $hit = New-Object System.Collections.Generic.List[int]
        for ($i = $firstRow; $i -le $lastRow; $i++) {
            if ($lines[$i].StartsWith('|', $ord) -and [string]::Equals($lines[$i].Split('|')[1].Trim(), $name, $ord)) { $hit.Add($i) }
        }
        if ($hit.Count -ne 1) { throw 'fila del catalogo ausente o repetida' }
        $fields = $lines[$hit[0]].Split('|')
        if ($fields.Count -ne 6) { throw 'fila del catalogo mal formada' }
        if (-not [string]::Equals($fields[3], $originCell, $ord)) { throw 'la celda de modelo no es la del origen' }
        $fields[3] = $targetCell
        $out[$hit[0]] = [string]::Join('|', $fields)
        if (-not [string]::Equals($out[$hit[0]], $lines[$hit[0]], $ord)) { $changed.Add($hit[0]) }
    }
    $catalogResult = $latin1.GetBytes([string]::Join($lf, $out))

    # Autocomprobacion: se vuelve a leer el resultado y se compara con la entrada.
    $chk = $latin1.GetString($catalogResult).Split([char]10)
    if ($chk.Count -ne $lines.Count) { throw 'autocomprobacion: cambio el numero de lineas' }
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($changed.Contains($i)) {
            $a = $lines[$i].Split('|')
            $b = $chk[$i].Split('|')
            if ($a.Count -ne 6 -or $b.Count -ne 6) { throw 'autocomprobacion: una fila cambio de forma' }
            foreach ($k in 0, 1, 2, 4, 5) {
                if (-not [string]::Equals($a[$k], $b[$k], $ord)) { throw 'autocomprobacion: cambio un campo distinto del modelo' }
            }
        }
        elseif (-not [string]::Equals($lines[$i], $chk[$i], $ord)) {
            throw 'autocomprobacion: cambio una linea fuera de las filas esperadas'
        }
    }
    if (-not ([string]::Equals($chk[$beginAt[0]], $markBegin, $ord) -and [string]::Equals($chk[$endAt[0]], $markEnd, $ord))) {
        throw 'autocomprobacion: cambiaron los marcadores'
    }
    foreach ($pair in $CatalogOrigin) {
        $role = ([string]$pair).Split('|')[0]
        $cell = Get-LevelCell $Level $role
        $want = ' ' + $cell.Model + ' '
        $name = $role.ToUpperInvariant()
        if ($isRules) { $name = '`' + $role + '`' }
        else { $want = ' `' + $cell.Model + '` ' }
        $seen = 0
        for ($i = $firstRow; $i -le $lastRow; $i++) {
            if ($chk[$i].StartsWith('|', $ord)) {
                $f = $chk[$i].Split('|')
                if ([string]::Equals($f[1].Trim(), $name, $ord)) {
                    $seen++
                    if (-not [string]::Equals($f[3], $want, $ord)) { throw 'autocomprobacion: la celda de modelo no es la del nivel' }
                }
            }
        }
        if ($seen -ne 1) { throw 'autocomprobacion: una fila no quedo una sola vez' }
    }
    return , $catalogResult
}

# Transformacion de textos con alias (Fase 4, T5, 3.5 del plan): funciones PURAS, sin E/S. Entrada: los bytes canonicos de
# un archivo (ya verificados contra el manifiesto en el Paso 2) y la tabla de formas $Forms: un diccionario ordinal
# forma de rol a forma de alias (minuscula, Capitalizada y MAYUSCULAS de cada par rol y alias de la tabla efectiva). Un
# hashtable de PowerShell no distingue mayusculas y mezclaria las tres formas. Los textos se decodifican en ISO-8859-1
# (un byte, un caracter): los bytes altos pasan intactos de ida y vuelta.

# Expresion de las formas con limite de palabra (enmienda E1). Una letra es [A-Za-z0-9_] o la pareja de caracteres C3
# seguido de 80 a BF (en UTF-8, U+00C0 a U+00FF: las letras latinas acentuadas); todo lo demas es limite (comillas
# angulares, signos de apertura, rayas, espacio duro, guion, barra, punto...). Dos lookbehind de ancho fijo y dos
# lookahead, sin IgnoreCase. Sin asterisco en este archivo: las clases usan {0,} y {1,}.
function New-AliasRegex($Forms) {
    $keys = New-Object 'string[]' $Forms.Count
    $Forms.Keys.CopyTo($keys, 0)
    [System.Array]::Sort($keys, [System.StringComparer]::Ordinal)
    $escaped = New-Object System.Collections.Generic.List[string]
    foreach ($key in $keys) { $escaped.Add([regex]::Escape($key)) }
    $alt = [string]::Join('|', $escaped.ToArray())
    $pattern = '(?<![A-Za-z0-9_])(?<!\u00c3[\u0080-\u00bf])(?:' + $alt + ')(?![A-Za-z0-9_])(?!\u00c3[\u0080-\u00bf])'
    return , (New-Object System.Text.RegularExpressions.Regex($pattern, [System.Text.RegularExpressions.RegexOptions]::CultureInvariant))
}

# Reemplazo de formas con limite de palabra en UNA sola pasada, de izquierda a derecha: lo ya reemplazado no se vuelve
# a examinar (nunca reemplazos sucesivos rol por rol). Funcion pura.
function ConvertTo-AliasText([string]$Text, $Forms) {
    if ($Forms.Count -eq 0) { return $Text }
    $regex = New-AliasRegex $Forms
    $found = $regex.Matches($Text)
    if ($found.Count -eq 0) { return $Text }
    $sb = New-Object System.Text.StringBuilder
    $pos = 0
    foreach ($hit in $found) {
        [void]$sb.Append($Text, $pos, $hit.Index - $pos)
        [void]$sb.Append([string]$Forms[$hit.Value])
        $pos = $hit.Index + $hit.Length
    }
    [void]$sb.Append($Text, $pos, $Text.Length - $pos)
    return $sb.ToString()
}

# La linea description: de un agente tiene la forma de una sola linea: solo ASCII imprimible, el valor no empieza por un
# indicador YAML y la linea siguiente es el cierre o una linea clave: (sin continuacion). Sin asterisco literal: se
# construye con [char]42.
function Test-AliasDescriptionLine($Lines, [int]$Index) {
    $line = [string]$Lines[$Index]
    if ($line -cnotmatch '^description: [\x20-\x7e]{1,}\z') { return $false }
    $indicators = '"''\[{|>&' + [string][char]42 + '!%@`'
    if ($line.Substring(13) -cmatch ('^[' + $indicators + ']')) { return $false }
    $next = [string]$Lines[$Index + 1]
    return ([string]::Equals($next, '---', [System.StringComparison]::Ordinal) -or ($next -cmatch '^[A-Za-z][A-Za-z0-9_-]{0,}:( |\z)'))
}

# Transformacion de un archivo de texto gestionado (3.5 del plan). $Kind: agent (agents/<rol>.md; $Role es el rol) o
# text (rules/agentes.md y docs/agentes.md). Funcion PURA: entrada los bytes canonicos, salida los bytes a escribir. Lanza
# (falla cerrada) ante un frontmatter que no entiende y ante cualquier fallo de la autocomprobacion; el llamador lo
# convierte en exit 1 antes de escribir. Solo se llama con una tabla efectiva no vacia.
#  agent: primera linea ---, cierre = primera linea posterior de tres guiones exactos; exactamente una linea name: <rol>
#   y una description: de una sola linea; ninguna otra linea del frontmatter (tools:, model:, hooks: y su bloque...) nombra
#   un rol con alias; la linea name: pasa a name: <alias> si el propio rol tiene alias; description: y el cuerpo pasan por
#   ConvertTo-AliasText; el resto del frontmatter no se toca.
#  text: todo el contenido pasa por ConvertTo-AliasText (sin excepciones por bloques de codigo ni enlaces).
#  Autocomprobacion del resultado releido: mismo numero de lineas, mismo cierre, lineas del frontmatter distintas de name:
#   y description: identicas, name: y description: con su forma, claves de primer nivel sin repetir, recorrido en paralelo
#   (fuera de las coincidencias, iguales; en ellas, el texto esperado) y sin residuo de ninguna forma de un rol con alias.
function ConvertTo-AliasBytes([byte[]]$Canon, [string]$Kind, [string]$Role, $Forms) {
    $ord = [System.StringComparison]::Ordinal
    $latin1 = [System.Text.Encoding]::GetEncoding(28591)
    $lf = [string][char]10
    $regex = New-AliasRegex $Forms
    $isAgent = Test-OrdinalEqual $Kind 'agent'
    if (-not ($isAgent -or (Test-OrdinalEqual $Kind 'text'))) { throw 'tipo de archivo desconocido' }
    $lines = $latin1.GetString($Canon).Split([char]10)
    $close = -1
    $nameIdx = -1
    $descIdx = -1
    $ownAlias = $null
    if ($Forms.ContainsKey($Role)) { $ownAlias = $Forms[$Role] }
    $outLines = New-Object System.Collections.Generic.List[string]
    if ($isAgent) {
        if ($lines.Count -lt 2 -or -not [string]::Equals($lines[0], '---', $ord)) { throw 'la primera linea no es ---' }
        for ($i = 1; $i -lt $lines.Count; $i++) {
            if ([string]::Equals($lines[$i], '---', $ord)) { $close = $i; break }
        }
        if ($close -lt 0) { throw 'frontmatter sin cierre' }
        # Regla 1 de ConvertTo-LevelBytes para TODAS las lineas del frontmatter: solo ASCII imprimible (sin retorno de
        # carro ni tabulador). Un CR oculto podria esconder una clave (color: x CR hooks: y) y solo importa con alias.
        for ($i = 1; $i -lt $close; $i++) {
            if ($lines[$i] -cmatch '[^\x20-\x7e]') {
                throw 'el frontmatter tiene un caracter fuera de ASCII imprimible (retorno de carro, tabulador u otro)'
            }
        }
        $names = New-Object System.Collections.Generic.List[int]
        $descs = New-Object System.Collections.Generic.List[int]
        for ($i = 1; $i -lt $close; $i++) {
            if ($lines[$i].StartsWith('name:', $ord)) { $names.Add($i) }
            if ($lines[$i].StartsWith('description:', $ord)) { $descs.Add($i) }
        }
        if ($names.Count -ne 1 -or -not [string]::Equals($lines[$names[0]], ('name: ' + $Role), $ord)) {
            throw 'debe haber exactamente una linea name: con el nombre del rol'
        }
        if ($descs.Count -ne 1) { throw 'debe haber exactamente una linea description:' }
        $nameIdx = $names[0]
        $descIdx = $descs[0]
        # La linea siguiente a name: es el cierre o una linea clave: (sin continuacion), como con description:.
        $nameNext = [string]$lines[$nameIdx + 1]
        if (-not ([string]::Equals($nameNext, '---', $ord) -or ($nameNext -cmatch '^[A-Za-z][A-Za-z0-9_-]{0,}:( |\z)'))) {
            throw 'la linea name: tiene continuacion en la linea siguiente'
        }
        if (-not (Test-AliasDescriptionLine $lines $descIdx)) { throw 'la linea description: no es de una sola linea con la forma esperada' }
        for ($i = 1; $i -lt $close; $i++) {
            if ($i -ne $nameIdx -and $i -ne $descIdx -and $regex.IsMatch($lines[$i])) {
                throw 'referencia a un rol en una linea del frontmatter que no se transforma'
            }
        }
        $outLines.AddRange([string[]]$lines)
        if ($null -ne $ownAlias) { $outLines[$nameIdx] = 'name: ' + $ownAlias }
        $outLines[$descIdx] = ConvertTo-AliasText $lines[$descIdx] $Forms
        $bodyIn = New-Object System.Collections.Generic.List[string]
        for ($i = $close + 1; $i -lt $lines.Count; $i++) { $bodyIn.Add($lines[$i]) }
        # Solo si hay lineas tras el cierre: un archivo que termina en --- sin LF final no tiene cuerpo (unir cero lineas da
        # "" y al partir saldria una linea de mas).
        if ($bodyIn.Count -gt 0) {
            $bodyOut = (ConvertTo-AliasText ([string]::Join($lf, $bodyIn.ToArray())) $Forms).Split([char]10)
            $outLines.RemoveRange($close + 1, $outLines.Count - $close - 1)
            $outLines.AddRange([string[]]$bodyOut)
        }
    }
    else {
        $outLines.AddRange([string[]]((ConvertTo-AliasText ([string]::Join($lf, $lines)) $Forms).Split([char]10)))
    }
    $aliasResult = $latin1.GetBytes([string]::Join($lf, $outLines.ToArray()))

    # Autocomprobacion: se relee el resultado y se compara con la entrada.
    $chk = $latin1.GetString($aliasResult).Split([char]10)
    if ($chk.Count -ne $lines.Count) { throw 'autocomprobacion: cambio el numero de lineas' }
    if ($isAgent) {
        $chkClose = -1
        for ($i = 1; $i -lt $chk.Count; $i++) {
            if ([string]::Equals($chk[$i], '---', $ord)) { $chkClose = $i; break }
        }
        if ($chk.Count -lt 2 -or -not [string]::Equals($chk[0], '---', $ord) -or $chkClose -ne $close) {
            throw 'autocomprobacion: cambio el cierre del frontmatter'
        }
        for ($i = 1; $i -lt $close; $i++) {
            if ($i -ne $nameIdx -and $i -ne $descIdx -and -not [string]::Equals($chk[$i], $lines[$i], $ord)) {
                throw 'autocomprobacion: cambio una linea del frontmatter'
            }
        }
        $expectName = 'name: ' + $Role
        if ($null -ne $ownAlias) { $expectName = 'name: ' + $ownAlias }
        if (-not [string]::Equals($chk[$nameIdx], $expectName, $ord)) { throw 'autocomprobacion: la linea name: no es la esperada' }
        if (-not (Test-AliasDescriptionLine $chk $descIdx)) {
            throw 'autocomprobacion: la linea description: ya no es de una sola linea'
        }
        $keysSeen = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::Ordinal)
        for ($i = 1; $i -lt $close; $i++) {
            $keyHit = [regex]::Match($chk[$i], '^([A-Za-z][A-Za-z0-9_-]{0,}):')
            if ($keyHit.Success -and -not $keysSeen.Add($keyHit.Groups[1].Value)) {
                throw 'autocomprobacion: clave de primer nivel repetida en la salida'
            }
        }
    }
    # Recorrido en paralelo: fuera de las coincidencias, caracter a caracter iguales; en cada coincidencia, el texto esperado.
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($i -eq $nameIdx) { continue }
        $src = [string]$lines[$i]
        $expect = New-Object System.Text.StringBuilder
        $pos = 0
        foreach ($hit in $regex.Matches($src)) {
            [void]$expect.Append($src, $pos, $hit.Index - $pos)
            [void]$expect.Append([string]$Forms[$hit.Value])
            $pos = $hit.Index + $hit.Length
        }
        [void]$expect.Append($src, $pos, $src.Length - $pos)
        if (-not [string]::Equals($expect.ToString(), [string]$chk[$i], $ord)) { throw 'autocomprobacion: una linea difiere de lo esperado' }
    }
    # Residuo: ninguna forma, con limite de palabra, de un rol con alias (V7 lo garantiza para un alias valido).
    foreach ($chkLine in $chk) {
        if ($regex.IsMatch($chkLine)) { throw 'autocomprobacion: queda una forma de un rol con alias' }
    }
    return , $aliasResult
}

# Carpeta de planes (Fase 5, T3). Posiciones de cada coincidencia del literal de la carpeta por defecto (docs/plans/) con
# limite izquierdo: el caracter anterior no existe o no es de A-Z, a-z, 0-9, _, ., / ni -. Asi mydocs/plans/ y x/docs/plans/ no
# casan. Recorrido manual con IndexOf ordinal (no usa la expresion de la autocomprobacion de ConvertTo-PlansBytes: dos caminos
# distintos para el mismo resultado). Funcion pura; devuelve una lista (sin desenrollar) de indices de izquierda a derecha.
function Get-PlansMatchIndexes([string]$Text) {
    $literal = $PlansDirDefault + '/'
    $hits = New-Object System.Collections.Generic.List[int]
    $pos = 0
    while ($true) {
        $idx = $Text.IndexOf($literal, $pos, [System.StringComparison]::Ordinal)
        if ($idx -lt 0) { break }
        $blocked = $false
        if ($idx -gt 0) {
            $c = [int]$Text[$idx - 1]
            $blocked = (($c -ge 65 -and $c -le 90) -or ($c -ge 97 -and $c -le 122) -or ($c -ge 48 -and $c -le 57) -or
                $c -eq 95 -or $c -eq 46 -or $c -eq 47 -or $c -eq 45)
        }
        if (-not $blocked) { $hits.Add($idx) }
        $pos = $idx + 1
    }
    return , $hits
}

# Sustituye cada coincidencia por <carpeta>/ en una sola pasada, de izquierda a derecha (lo ya reemplazado no se examina
# otra vez). La carpeta ya paso Get-PlansDirProblem: alfabeto cerrado, nunca una ruta del sistema de archivos.
function ConvertTo-PlansText([string]$Text, [string]$PlansDir) {
    $hits = Get-PlansMatchIndexes $Text
    $sb = New-Object System.Text.StringBuilder
    $pos = 0
    for ($k = 0; $k -lt $hits.Count; $k++) {
        [void]$sb.Append($Text, $pos, $hits[$k] - $pos)
        [void]$sb.Append($PlansDir + '/')
        $pos = $hits[$k] + $PlansDirDefault.Length + 1
    }
    [void]$sb.Append($Text, $pos, $Text.Length - $pos)
    return $sb.ToString()
}

# Carpeta de planes (Fase 5, T3): aplica plans_dir a un archivo gestionado, dentro de $Bytes (los bytes con alias; el hook y los
# demas archivos no pasan por aqui). Kind = agent (agents/<rol>.md de los nueve) o text (rules/agentes.md y docs/agentes.md).
# Funcion PURA: sin E/S, decodifica en ISO-8859-1 (un byte, un caracter: los bytes altos se conservan) y trabaja por lineas LF.
# Falla cerrada (lanza): el llamador lo convierte en exit 1 antes de escribir. Solo se llama con carpeta efectiva.
#  agent: primera linea ---, cierre = primera linea posterior de tres guiones exactos; una coincidencia dentro del frontmatter es
#   un error (no se reescribe una description: ni un bloque hooks:); solo se sustituye en el cuerpo.
#  text: todo el contenido, sin excepciones por bloques de codigo ni enlaces.
#  Autocomprobacion del resultado releido: mismo numero de lineas, en un agente el frontmatter identico y el cierre en el mismo
#   indice, recorrido en paralelo (fuera de las coincidencias, iguales; en cada una, <carpeta>/) con la expresion de limite
#   izquierdo y numero de reemplazos igual al de coincidencias.
function ConvertTo-PlansBytes([byte[]]$Bytes, [string]$Kind, [string]$PlansDir) {
    $ord = [System.StringComparison]::Ordinal
    $latin1 = [System.Text.Encoding]::GetEncoding(28591)
    $lf = [string][char]10
    $isAgent = Test-OrdinalEqual $Kind 'agent'
    if (-not ($isAgent -or (Test-OrdinalEqual $Kind 'text'))) { throw 'tipo de archivo desconocido' }
    if ($null -ne (Get-PlansDirProblem $PlansDir)) { throw 'la carpeta de planes no es valida' }
    $lines = $latin1.GetString($Bytes).Split([char]10)
    $close = -1
    $outLines = New-Object System.Collections.Generic.List[string]
    if ($isAgent) {
        if ($lines.Count -lt 2 -or -not [string]::Equals($lines[0], '---', $ord)) { throw 'la primera linea no es ---' }
        for ($i = 1; $i -lt $lines.Count; $i++) {
            if ([string]::Equals($lines[$i], '---', $ord)) { $close = $i; break }
        }
        if ($close -lt 0) { throw 'frontmatter sin cierre' }
        for ($i = 0; $i -le $close; $i++) {
            if ((Get-PlansMatchIndexes $lines[$i]).Count -gt 0) { throw 'referencia a la carpeta de planes en el frontmatter' }
        }
        $outLines.AddRange([string[]]$lines)
        $bodyIn = New-Object System.Collections.Generic.List[string]
        for ($i = $close + 1; $i -lt $lines.Count; $i++) { $bodyIn.Add($lines[$i]) }
        # Solo si hay lineas tras el cierre: un archivo que termina en --- sin LF final no tiene cuerpo.
        if ($bodyIn.Count -gt 0) {
            $bodyOut = (ConvertTo-PlansText ([string]::Join($lf, $bodyIn.ToArray())) $PlansDir).Split([char]10)
            $outLines.RemoveRange($close + 1, $outLines.Count - $close - 1)
            $outLines.AddRange([string[]]$bodyOut)
        }
    }
    else {
        $outLines.AddRange([string[]]((ConvertTo-PlansText ([string]::Join($lf, $lines)) $PlansDir).Split([char]10)))
    }
    $plansResult = $latin1.GetBytes([string]::Join($lf, $outLines.ToArray()))

    # Autocomprobacion: se relee el resultado y se compara con la entrada.
    $chk = $latin1.GetString($plansResult).Split([char]10)
    if ($chk.Count -ne $lines.Count) { throw 'autocomprobacion: cambio el numero de lineas' }
    if ($isAgent) {
        $chkClose = -1
        for ($i = 1; $i -lt $chk.Count; $i++) {
            if ([string]::Equals($chk[$i], '---', $ord)) { $chkClose = $i; break }
        }
        if ($chk.Count -lt 2 -or -not [string]::Equals($chk[0], '---', $ord) -or $chkClose -ne $close) {
            throw 'autocomprobacion: cambio el cierre del frontmatter'
        }
        for ($i = 0; $i -le $close; $i++) {
            if (-not [string]::Equals($chk[$i], $lines[$i], $ord)) { throw 'autocomprobacion: cambio una linea del frontmatter' }
        }
    }
    # Recorrido en paralelo: fuera de las coincidencias, caracter a caracter iguales; en cada coincidencia, <carpeta>/.
    $rx = New-Object System.Text.RegularExpressions.Regex('(?<![A-Za-z0-9_./-])docs/plans/', [System.Text.RegularExpressions.RegexOptions]::CultureInvariant)
    $total = 0
    for ($i = 0; $i -lt $lines.Count; $i++) {
        $src = [string]$lines[$i]
        $expect = New-Object System.Text.StringBuilder
        $pos = 0
        foreach ($hit in $rx.Matches($src)) {
            [void]$expect.Append($src, $pos, $hit.Index - $pos)
            [void]$expect.Append($PlansDir + '/')
            $pos = $hit.Index + $hit.Length
            $total++
        }
        [void]$expect.Append($src, $pos, $src.Length - $pos)
        if (-not [string]::Equals($expect.ToString(), [string]$chk[$i], $ord)) { throw 'autocomprobacion: una linea difiere de lo esperado' }
    }
    if ($total -ne (Get-PlansMatchIndexes ([string]::Join($lf, $lines))).Count) {
        throw 'autocomprobacion: el numero de reemplazos no es el de coincidencias'
    }
    return , $plansResult
}

try {
    $Source = $PSScriptRoot
    if ([string]::IsNullOrEmpty($Source)) {
        Stop-Install 1 'error: no se pudo determinar la carpeta del script. Ejecuta install.ps1 con -File.'
    }
    # Origen no valido (Fase 8, T3; Fase 11, T1 y T2): la ruta va tal cual al puntero y solo se acepta si cumple Get-SourceProblem
    # (texto) y Get-SourceDiskProblem (unidad fija y sin reanalisis): la misma definicion que el lanzador. Exit 1 antes de
    # escribir, tambien con -DryRun, con un mensaje fijo que no repite la ruta.
    $sourceProblem = Get-SourceProblem $Source
    if ($null -ne $sourceProblem) { Stop-Install 1 $sourceProblem }
    $sourceDiskProblem = Get-SourceDiskProblem $Source
    if ($null -ne $sourceDiskProblem) { Stop-Install 1 $sourceDiskProblem }
    if ([string]::IsNullOrWhiteSpace($Target)) {
        Stop-Install 1 'error: -Target no puede estar vacio.'
    }
    $TargetFull = Resolve-FsPath $Target '-Target'
    # Ni -Target ni ninguna carpeta que lo contenga puede ser un archivo (-DryRun y la real coinciden).
    $walk = $TargetFull
    while (-not [string]::IsNullOrEmpty($walk)) {
        if ([System.IO.File]::Exists($walk)) {
            Stop-Install 1 ('error: -Target o una carpeta que lo contiene es un archivo: ' + (Format-Safe $walk))
        }
        $walk = [System.IO.Path]::GetDirectoryName($walk)
    }
    if ([string]::IsNullOrWhiteSpace($BackupDir)) {
        # Respaldo por defecto: hermano del destino (<Target>-backup-<fecha>). Si -Target es la raiz de
        # una unidad no hay hermano posible ("C:-backup-..." seria relativo a la unidad): se rechaza y
        # se pide -BackupDir explicito, en lugar de elegir en silencio otra ubicacion como %TEMP%.
        $trimmed = $TargetFull.TrimEnd('\', '/')
        $rootTrimmed = [System.IO.Path]::GetPathRoot($TargetFull).TrimEnd('\', '/')
        if ($trimmed -eq $rootTrimmed) {
            Stop-Install 1 'error: -Target es la raiz de una unidad; indica -BackupDir para el respaldo.'
        }
        $BackupFull = $trimmed + '-backup-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
    }
    else {
        $BackupFull = Resolve-FsPath $BackupDir '-BackupDir'
    }

    # El respaldo no puede estar dentro del destino (ni ser el destino): Claude Code podria cargar
    # agentes de subcarpetas de ~/.claude. Prefijo con separador: destino-x no esta dentro de destino.
    $targetPrefix = $TargetFull.TrimEnd('\', '/') + '\'
    $backupPrefix = $BackupFull.TrimEnd('\', '/') + '\'
    if ($backupPrefix.StartsWith($targetPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        Stop-Install 1 ('error: -BackupDir no puede estar dentro de -Target (ni ser -Target): ' + (Format-Safe $BackupFull))
    }

    # Raiz de escritura (Fase 9, T1): donde se LEE, escribe, respalda y verifica. Sin -Project es -Target (identidad).
    $ProjectMode = $PSBoundParameters.ContainsKey('Project')
    $WriteRoot = $TargetFull
    # Raiz y prefijo de las comprobaciones de punto de reanalisis (Find-Reparse $ReparseRoot ($ReparsePre + ruta)): sin -Project son -Target
    # y vacio (identidad); en modo proyecto, la carpeta del PROYECTO y .claude/, para que cambiar <Project> por una junction entre validar
    # y escribir tambien falle cerrado (con $WriteRoot como raiz el chequeo empezaria en .claude y no la veria).
    $ReparseRoot = $TargetFull
    $ReparsePre = ''
    # Modo proyecto (Fase 9, T1): -Project se valida ANTES de leer nada mas, tambien con -DryRun (exit 1, sin escribir). La raiz de
    # escritura pasa a <Project>\.claude; el respaldo sigue junto a -Target y nunca puede quedar dentro del proyecto.
    # Decisiones propias de la T1, documentadas aqui: (a) una configuracion de proyecto {} da exit 1 (falta level), no el nivel 5; (b) la
    # carpeta personal no es un proyecto (exit 1); (c) -BackupDir dentro del proyecto da exit 1 (el respaldo va junto a -Target); (d) el
    # origen se verifica ENTERO (los 39 archivos del manifiesto, Paso 2) aunque solo se copien cinco agentes; (e) las carpetas se comparan
    # por identidad (volumen e indice de archivo), no por texto, y ninguna carpeta superior del proyecto puede ser un enlace.
    if ($ProjectMode) {
        if ([string]::IsNullOrWhiteSpace($Project)) { Stop-Install 1 'error: -Project no puede estar vacio.' }
        $ProjectFull = Resolve-FsPath $Project '-Project'
        $projectProblem = Get-ProjectProblem $ProjectFull $TargetFull
        if ($null -ne $projectProblem) {
            Stop-Install 1 ('error: -Project no es valido: ' + $projectProblem + '. No se escribio nada.')
        }
        $projectPrefix = $ProjectFull.TrimEnd([char]92, [char]47) + [string][char]92
        $backupInProject = $backupPrefix.StartsWith($projectPrefix, [System.StringComparison]::OrdinalIgnoreCase)
        if (-not $backupInProject) {
            $backupChain = Get-PathChain $BackupFull
            if ($backupChain.Ids.Contains((Get-FolderIdentity $ProjectFull))) { $backupInProject = $true }
        }
        if ($backupInProject) {
            Stop-Install 1 'error: -BackupDir no puede estar dentro del proyecto. No se escribio nada.'
        }
        $WriteRoot = Join-Path $ProjectFull '.claude'
        $ReparseRoot = $ProjectFull
        $ReparsePre = '.claude/'
    }

    # Validacion de la tabla de niveles: antes de leer el origen y sin escribir nada.
    $levelProblem = Get-LevelTableProblem
    if ($null -ne $levelProblem) {
        Stop-Install 1 ('error: la tabla de niveles de install.ps1 no es valida: ' + $levelProblem + '. No se escribio nada.')
    }

    # Validacion de la tabla de nombres anteriores (Fase 6): dato del script, antes de leer el origen y sin escribir nada.
    $legacyProblem = Get-LegacyTableProblem
    if ($null -ne $legacyProblem) {
        Stop-Install 1 ('error: la tabla de nombres anteriores de install.ps1 no es valida: ' + $legacyProblem + '. No se escribio nada.')
    }

    # Paso 1: cargar y validar el manifiesto.
    $manifestPath = Join-Path $Source $ManifestName
    if (-not [System.IO.File]::Exists($manifestPath)) {
        Stop-Install 1 ('error: falta ' + $ManifestName + ' junto a install.ps1.')
    }
    try {
        $manifest = Read-Manifest $manifestPath
    }
    catch {
        Stop-Install 1 ('error: ' + $ManifestName + ' no es valido: ' + (Get-ErrorText $_))
    }

    # Paso 2: verificar el origen. No se escribe nada.
    # Se lee cada archivo UNA vez: los bytes canonicos verificados aqui son los que se escriben (no se
    # vuelve a leer el origen entre verificar y copiar).
    $bad = New-Object System.Collections.Generic.List[string]
    $canonSrc = @{}
    foreach ($rel in $manifest.Order) {
        $src = ConvertTo-LocalPath $Source $rel
        if (-not [System.IO.File]::Exists($src)) {
            $bad.Add($rel + ' (falta en el origen)')
        }
        else {
            $canon = ConvertTo-CanonicalBytes ([System.IO.File]::ReadAllBytes($src))
            if ((Get-Sha256Hex $canon) -cne $manifest.Hashes[$rel]) {
                $bad.Add($rel + ' (el hash no coincide con el manifiesto)')
            }
            else {
                $canonSrc[$rel] = $canon
            }
        }
    }
    if ($bad.Count -gt 0) {
        Stop-Install 2 ("error: el origen no coincide con " + $ManifestName + ":`n  " + ($bad -join "`n  ") +
            "`nRevisa con git status / git diff que cambio y restaura el archivo o vuelve a clonar el commit revisado." +
            "`nSi eres mantenedor y el cambio es intencional, regenera el manifiesto con: python -B tools/build_manifest.py")
    }

    # Configuracion: leer y validar <Target>/synclayer-config.json (solo lectura; nunca se escribe, respalda,
    # clasifica ni borra). Ausente: nivel 5. Carpeta, punto de reanalisis, ilegible o invalido: exit 1 antes
    # de escribir nada, tambien en -DryRun. El punto de reanalisis se vuelve a comprobar tras leer.
    $configPath = Join-Path $TargetFull $ConfigName
    $level = 5
    $levelFromFile = $false
    $script:ConfigAliasPairs = New-Object System.Collections.Generic.List[object]
    $script:ConfigPlansPair = $null
    $plansEffective = $null
    $badLink = Find-Reparse $TargetFull $ConfigName
    if ($null -ne $badLink) { Stop-Install 1 ((Get-ReparseMessage $badLink) + ' No se escribio nada.') }
    if ([System.IO.Directory]::Exists($configPath)) {
        Stop-Install 1 ('error: ' + $ConfigName + ' no es valido: es una carpeta, no un archivo. No se escribio nada.')
    }
    if ([System.IO.File]::Exists($configPath)) {
        try {
            $level = [int](Read-LevelConfig $configPath)
        }
        catch {
            Stop-Install 1 ('error: ' + $ConfigName + ' no es valido: ' + (Get-ErrorText $_) + '. No se escribio nada.')
        }
        $badLink = Find-Reparse $TargetFull $ConfigName
        if ($null -ne $badLink) { Stop-Install 1 ((Get-ReparseMessage $badLink) + ' No se escribio nada.') }
        $levelFromFile = $true
        # La tabla de alias (clave aliases, Fase 4) se valida entera aqui, antes de leer el estado y de escribir:
        # exit 1 tambien con -DryRun. El mensaje nombra el rol y un motivo fijo, nunca el valor del alias.
        $aliasProblem = Get-AliasTableProblem $script:ConfigAliasPairs $manifest.Order
        if ($null -ne $aliasProblem) {
            Stop-Install 1 ('error: ' + $ConfigName + ' no es valido: ' + $aliasProblem + '. No se escribio nada.')
        }
        # La carpeta de planes (clave plans_dir, Fase 5) se valida despues de la tabla de alias y antes de leer el
        # estado y de escribir: exit 1 tambien con -DryRun. El mensaje lleva un motivo fijo, nunca el valor. Carpeta
        # efectiva = un valor valido distinto de docs/plans; es texto que se muestra, nunca una ruta.
        if ($null -ne $script:ConfigPlansPair) {
            $plansProblem = Get-PlansDirProblem $script:ConfigPlansPair.Value
            if ($null -ne $plansProblem) {
                Stop-Install 1 ('error: ' + $ConfigName + ' no es valido: ' + $plansProblem + '. No se escribio nada.')
            }
            if (-not (Test-OrdinalEqual $script:ConfigPlansPair.Value $PlansDirDefault)) {
                $plansEffective = [string]$script:ConfigPlansPair.Value
            }
        }
    }
    # Modo proyecto (Fase 9, T1): el nivel sale de <Project>\.claude\synclayer-config.json (obligatorio, solo la clave level; aliases y
    # plans_dir dan exit 1 con un motivo fijo). Los alias y la carpeta de planes son los de la GLOBAL, ya leidos arriba; el nivel de la
    # global se ignora. Lectura unica y defensiva (la misma que la global); la lectura no pisa los pares de alias ni la carpeta de planes.
    # Manifiesto COMPLETO del origen: en modo proyecto $manifest pasa a ser solo el subconjunto de copias, pero Read-State necesita todas las rutas.
    $fullManifestOrder = @($manifest.Order)
    if ($ProjectMode) {
        $projectConfigPath = Join-Path $WriteRoot $ConfigName
        $badLink = Find-Reparse $ReparseRoot ($ReparsePre + $ConfigName)
        if ($null -ne $badLink) { Stop-Install 1 ((Get-ReparseMessage $badLink) + ' No se escribio nada.') }
        if ([System.IO.Directory]::Exists($projectConfigPath)) {
            Stop-Install 1 ('error: ' + $ConfigName + ' del proyecto no es valido: es una carpeta, no un archivo. No se escribio nada.')
        }
        if (-not [System.IO.File]::Exists($projectConfigPath)) {
            Stop-Install 1 ('error: el proyecto no tiene nivel propio: falta ' + $ConfigName + ' en su carpeta .claude. No se escribio nada.')
        }
        $savedAliasPairs = $script:ConfigAliasPairs
        $savedPlansPair = $script:ConfigPlansPair
        try {
            $level = [int](Read-LevelConfig $projectConfigPath -LevelOnly)
        }
        catch {
            Stop-Install 1 ('error: ' + $ConfigName + ' del proyecto no es valido: ' + (Get-ErrorText $_) + '. No se escribio nada.')
        }
        $script:ConfigAliasPairs = $savedAliasPairs
        $script:ConfigPlansPair = $savedPlansPair
        $badLink = Find-Reparse $ReparseRoot ($ReparsePre + $ConfigName)
        if ($null -ne $badLink) { Stop-Install 1 ((Get-ReparseMessage $badLink) + ' No se escribio nada.') }
        $levelFromFile = $true
        # Subconjunto del manifiesto (D21): los agentes de $LevelAgents cuyo origen no lleva bloque hooks:, calculado del frontmatter
        # (nunca de una lista fija de nombres). Desde aqui $manifest solo tiene esas entradas: Pasos 3 a 9, el estado y los alias
        # (ya validados contra el manifiesto entero) trabajan sobre ellas. Ni el hook, ni los textos, ni las skills, ni el lanzador.
        $projectOrder = New-Object System.Collections.Generic.List[string]
        # Roles excluidos de las copias por llevar hooks: (de $LevelAgents) y roles con guarda de todo el origen (para avisar si el proyecto ya
        # trae un agente propio con ese nombre o con su alias). Los dos salen del frontmatter del origen, nunca de una lista fija.
        $projectExcluded = New-Object System.Collections.Generic.List[string]
        $projectGuardRoles = New-Object System.Collections.Generic.List[string]
        foreach ($rel in $manifest.Order) {
            $projectRole = [regex]::Match($rel, '^agents/([a-z0-9_-]+)\.md\z')
            if ($projectRole.Success) {
                $projectRoleName = $projectRole.Groups[1].Value
                if (Test-OrdinalIn $LevelAgents $projectRoleName) {
                    try {
                        $projectHasHooks = Test-FrontmatterHasHooks $canonSrc[$rel]
                    }
                    catch {
                        Stop-Install 1 ('error: no se puede leer el frontmatter de ' + $rel + ': ' + (Get-ErrorText $_) + '. No se escribio nada.')
                    }
                    if ($projectHasHooks) {
                        $projectExcluded.Add($projectRoleName)
                        $projectGuardRoles.Add($projectRoleName)
                    }
                    else { $projectOrder.Add($rel) }
                }
                else {
                    # Un agente fuera de $LevelAgents nunca se copia: su frontmatter solo sirve para el aviso, y uno ilegible no detiene.
                    $otherHasHooks = $false
                    try { $otherHasHooks = Test-FrontmatterHasHooks $canonSrc[$rel] } catch { $otherHasHooks = $false }
                    if ($otherHasHooks) { $projectGuardRoles.Add($projectRoleName) }
                }
            }
        }
        if ($projectOrder.Count -eq 0) {
            Stop-Install 1 'error: el origen no trae ningun agente que se pueda copiar a un proyecto. No se escribio nada.'
        }
        $manifest = @{ Order = $projectOrder; Hashes = $manifest.Hashes }
    }
    # Avisos de entorno (T6): con el nivel 1 a 4, dos variables anulan el model: y el effort: de los agentes
    # y el nivel no lo puede lograr. Solo lectura (GetEnvironmentVariable): el instalador no define, cambia ni
    # borra variables, y NUNCA imprime el valor, solo el nombre y un texto fijo. Salen por stderr, antes del
    # bloque Nivel y de la salida de -DryRun (asi se ven tambien en -DryRun), sin cambiar el codigo de
    # salida. Con el nivel 5 no hay aviso: quien no configuro nada no ve una linea nueva.
    if ($level -ne 5) {
        if (-not [string]::IsNullOrEmpty([System.Environment]::GetEnvironmentVariable('CLAUDE_CODE_SUBAGENT_MODEL_FORCE'))) {
            Write-Err ('aviso: CLAUDE_CODE_SUBAGENT_MODEL_FORCE esta definida: Claude Code ignora el model: de los agentes y el nivel ' + $level + ' no cambia el modelo.')
        }
        if (-not [string]::IsNullOrEmpty([System.Environment]::GetEnvironmentVariable('CLAUDE_CODE_EFFORT_LEVEL'))) {
            Write-Err 'aviso: CLAUDE_CODE_EFFORT_LEVEL esta definida: tiene prioridad sobre el effort: de los agentes.'
        }
    }

    # Tabla efectiva de alias (pares rol a alias con alias distinto del rol), ya validada con la configuracion. Vacia
    # (sin aliases, aliases vacio o cada alias igual a su rol): nada cambia, ni la salida ni los bytes, y no se llama a
    # ninguna funcion de transformacion.
    $aliasEffective = Get-AliasEffective $script:ConfigAliasPairs
    # Modo proyecto (Fase 9, T1): un agente propio del proyecto con el nombre de un rol con guarda (o con su alias) reemplaza al global y sus
    # hooks: no se ejecutan en una copia de proyecto. Solo se avisa (stderr, mismo texto en -DryRun): SyncLayer no lo toca ni cambia el exit code.
    if ($ProjectMode) {
        foreach ($guardRole in $projectGuardRoles) {
            $guardNames = New-Object System.Collections.Generic.List[string]
            $guardNames.Add($guardRole)
            foreach ($aliasPick in $aliasEffective) {
                if (Test-OrdinalEqual $aliasPick.Role $guardRole) { $guardNames.Add($aliasPick.Alias) }
            }
            foreach ($guardName in $guardNames) {
                $guardRel = 'agents/' + $guardName + '.md'
                if ([System.IO.File]::Exists((ConvertTo-LocalPath $WriteRoot $guardRel))) {
                    Write-Err ('aviso: ' + $guardRel + ': agente con guarda en el proyecto: sus hooks: no se ejecutan y reemplaza al global; SyncLayer no lo toca.')
                }
            }
        }
    }
    # Ruta de destino por rol (Fase 4, T4 y T5): $destRel[$rel] es la ruta (relativa a -Target) donde se LEE, ESCRIBE,
    # RESPALDA y VERIFICA el archivo del rol $rel; $rel (la ruta del manifiesto) sigue siendo el rol: origen,
    # $outBytes, $outHash, tabla de niveles y estado (path). Es la identidad salvo para el agents/<rol>.md de un rol
    # con alias en la tabla efectiva (agents/<alias>.md; si el archivo del rol no esta en el manifiesto no hay nada que
    # renombrar). Diccionario ordinal: nunca sale de una ruta del estado ni del entorno.
    $destRel = New-Object 'System.Collections.Generic.Dictionary[string,string]' ([System.StringComparer]::Ordinal)
    foreach ($rel in $manifest.Order) { $destRel[$rel] = $rel }
    foreach ($aliasPick in $aliasEffective) {
        $aliasRoleRel = 'agents/' + $aliasPick.Role + '.md'
        if ($destRel.ContainsKey($aliasRoleRel)) { $destRel[$aliasRoleRel] = 'agents/' + $aliasPick.Alias + '.md' }
    }
    # Alias: fin del bloque de rutas. Aqui las pruebas inyectan un destRel distinto; lo de abajo lo revisa.
    # Defensa en profundidad: toda ruta de destino, venga de donde venga, se valida antes de usarla.
    $destProblem = Get-DestRelProblem $destRel $manifest.Order
    if ($null -ne $destProblem) {
        Stop-Install 1 ('error: la ruta de destino de ' + $destProblem + '. No se escribio nada.')
    }
    # Bytes con alias (Fase 4, T5): con una tabla efectiva no vacia, los nueve agentes y los dos textos (rules/agentes.md
    # y docs/agentes.md) pasan por ConvertTo-AliasBytes (3.5 del plan); los demas archivos, el hook incluido, quedan en
    # los bytes del origen. Sin alias no se llama a la transformacion. Un error de transformacion es un defecto del
    # origen que el manifiesto no detecta: exit 1 antes de escribir, tambien en -DryRun. Los bytes con alias no los cubre
    # el hash del manifiesto: se verifican contra $outHash en los Pasos 7 y 8. El bloque Planes y despues el bloque Nivel parten de estos bytes.
    $aliasForms = New-Object 'System.Collections.Generic.Dictionary[string,string]' ([System.StringComparer]::Ordinal)
    foreach ($aliasPick in $aliasEffective) {
        $aliasForms[$aliasPick.Role] = $aliasPick.Alias
        $aliasForms[$aliasPick.Role.Substring(0, 1).ToUpperInvariant() + $aliasPick.Role.Substring(1)] = $aliasPick.Alias.Substring(0, 1).ToUpperInvariant() + $aliasPick.Alias.Substring(1)
        $aliasForms[$aliasPick.Role.ToUpperInvariant()] = $aliasPick.Alias.ToUpperInvariant()
    }
    # Catalogo por nivel (Fase 8, T4, 3.8 del plan): con el nivel 1 a 4, rules/agentes.md y docs/agentes.md pasan por
    # ConvertTo-LevelCatalogBytes ANTES de los alias (la fila del catalogo se localiza por rol; despues llevaria el alias) y cambian la
    # celda de modelo de los seis agentes de $CatalogOrigin por la de $LevelRows. Con el nivel 5 no se llama a la funcion: los bytes son
    # los del origen. Orden: catalogo, alias, planes, nivel. Un error es un defecto del origen que el manifiesto no detecta: exit 1 antes
    # de escribir, tambien en -DryRun, con un motivo fijo. Estos bytes no los cubre el hash del manifiesto: se verifican contra $outHash.
    $catalogBytes = @{}
    foreach ($rel in $manifest.Order) {
        $bytesCatalog = $canonSrc[$rel]
        if ($level -ne 5) {
            $catalogKind = $null
            if (Test-OrdinalEqual $rel 'rules/agentes.md') { $catalogKind = 'rules' }
            elseif (Test-OrdinalEqual $rel 'docs/agentes.md') { $catalogKind = 'guide' }
            if ($null -ne $catalogKind) {
                try {
                    $bytesCatalog = ConvertTo-LevelCatalogBytes $canonSrc[$rel] $catalogKind $level
                }
                catch {
                    Stop-Install 1 ('error: no se puede aplicar el nivel ' + $level + ' al catalogo de ' + $rel + ': ' + (Get-ErrorText $_) + '. No se escribio nada.')
                }
            }
        }
        $catalogBytes[$rel] = $bytesCatalog
    }
    $aliasBytes = @{}
    foreach ($rel in $manifest.Order) {
        $bytesAlias = $catalogBytes[$rel]
        if ($aliasForms.Count -gt 0) {
            $aliasKind = $null
            $aliasOwnRole = ''
            $aliasMatch = [regex]::Match($rel, '^agents/([a-z0-9_-]+)\.md\z')
            if ($aliasMatch.Success -and (Test-OrdinalIn $AliasRoles $aliasMatch.Groups[1].Value)) {
                $aliasKind = 'agent'
                $aliasOwnRole = $aliasMatch.Groups[1].Value
            }
            elseif ((Test-OrdinalEqual $rel 'rules/agentes.md') -or (Test-OrdinalEqual $rel 'docs/agentes.md')) {
                $aliasKind = 'text'
            }
            if ($null -ne $aliasKind) {
                try {
                    $bytesAlias = ConvertTo-AliasBytes $catalogBytes[$rel] $aliasKind $aliasOwnRole $aliasForms
                }
                catch {
                    Stop-Install 1 ('error: no se pueden aplicar los alias a ' + $rel + ': ' + (Get-ErrorText $_) + '. No se escribio nada.')
                }
            }
        }
        $aliasBytes[$rel] = $bytesAlias
    }

    # Planes: carpeta de planes (Fase 5, T3). Con carpeta efectiva (un plans_dir valido distinto de docs/plans), los nueve agentes
    # y los dos textos (rules/agentes.md y docs/agentes.md) pasan por ConvertTo-PlansBytes, que cambia el literal docs/plans/ del
    # cuerpo por <carpeta>/; el bloque reescribe en su sitio $aliasBytes[$rel]. Desde aqui $aliasBytes son los bytes con alias y con
    # carpeta de planes (el nombre se conserva: el bloque Nivel parte de ellos y una prueba fija su texto). Orden: alias, planes,
    # nivel. Sin carpeta efectiva no se llama a ninguna funcion de transformacion y los bytes no cambian. El hook y los demas
    # archivos no se transforman. Un error de transformacion es un defecto del origen que el manifiesto no detecta: exit 1 antes de
    # escribir, tambien en -DryRun, con un motivo fijo (nunca el valor de la carpeta). La carpeta es solo texto que se inserta.
    if ($null -ne $plansEffective) {
        foreach ($rel in $manifest.Order) {
            $plansKind = $null
            $plansMatch = [regex]::Match($rel, '^agents/([a-z0-9_-]+)\.md\z')
            if ($plansMatch.Success -and (Test-OrdinalIn $AliasRoles $plansMatch.Groups[1].Value)) {
                $plansKind = 'agent'
            }
            elseif ((Test-OrdinalEqual $rel 'rules/agentes.md') -or (Test-OrdinalEqual $rel 'docs/agentes.md')) {
                $plansKind = 'text'
            }
            if ($null -ne $plansKind) {
                try {
                    $aliasBytes[$rel] = ConvertTo-PlansBytes $aliasBytes[$rel] $plansKind $plansEffective
                }
                catch {
                    Stop-Install 1 ('error: no se puede aplicar la carpeta de planes a ' + $rel + ': ' + (Get-ErrorText $_) + '. No se escribio nada.')
                }
            }
        }
    }

    # Nivel: bytes a escribir por archivo. Con el nivel 5 (el repositorio) son los bytes de $aliasBytes (los canonicos
    # del origen, con alias y carpeta de planes si hay tabla efectiva) y NO se llama al renderizado. Con el nivel 1 a 4, los seis agentes de $LevelAgents que esten en el
    # manifiesto pasan por ConvertTo-LevelBytes con su celda de $LevelRows; el resto (salomon, hector,
    # sherlock, el hook, las reglas, la guia) queda en los bytes de $aliasBytes (los del origen, o con alias y carpeta de planes si los hay; las reglas y la guia, ademas, con la celda de modelo del catalogo con el nivel 1 a 4). Un error de renderizado es un
    # defecto del origen que el manifiesto no detecta: exit 1 antes de escribir, tambien en -DryRun.
    # $outHash (hash de $outBytes) es lo que clasifica, verifica y se guarda en el estado como written.
    # Sin tabla efectiva de alias ni carpeta de planes efectiva, con el nivel 5 los mensajes de verificacion dicen lo de siempre (el manifiesto):
    # quien no configura nada ve la misma salida que antes, salvo la linea Nivel:. Con alias se anade "y los alias"; con carpeta de planes efectiva, "y la carpeta de planes".
    # Con el nivel 1 a 4 el hash esperado ya no es el del manifiesto.
    $verifyWhat = 'el manifiesto'
    if ($level -ne 5) { $verifyWhat = 'lo esperado para el nivel ' + $level }
    # Con alias (tabla efectiva no vacia) el hash esperado tampoco es el del manifiesto: los bytes llevan los alias.
    if ($aliasForms.Count -gt 0) { $verifyWhat = 'lo esperado para el nivel ' + $level + ' y los alias' }
    # Con carpeta de planes efectiva tampoco: los textos llevan la carpeta (y los alias, si los hay).
    if ($null -ne $plansEffective) {
        if ($aliasForms.Count -gt 0) { $verifyWhat = 'lo esperado para el nivel ' + $level + ', los alias y la carpeta de planes' }
        else { $verifyWhat = 'lo esperado para el nivel ' + $level + ' y la carpeta de planes' }
    }
    $outBytes = @{}
    $outHash = @{}
    $adjustLines = New-Object System.Collections.Generic.List[string]
    foreach ($rel in $manifest.Order) {
        $bytesOut = $aliasBytes[$rel]
        if ($level -ne 5) {
            $agentMatch = [regex]::Match($rel, '^agents/([a-z0-9_-]+)\.md\z')
            if ($agentMatch.Success -and (Test-OrdinalIn $LevelAgents $agentMatch.Groups[1].Value)) {
                try {
                    $cell = Get-LevelCell $level $agentMatch.Groups[1].Value
                    $bytesOut = ConvertTo-LevelBytes $aliasBytes[$rel] $cell.Model $cell.Effort
                }
                catch {
                    Stop-Install 1 ('error: no se puede aplicar el nivel ' + $level + ' a ' + $rel + ': ' + (Get-ErrorText $_) + '. No se escribio nada.')
                }
                $adjustLines.Add('Ajuste: ' + $destRel[$rel] + '  model: ' + $cell.Model + '  effort: ' + $cell.Effort)
            }
        }
        $outBytes[$rel] = $bytesOut
        $outHash[$rel] = Get-Sha256Hex $bytesOut
    }
    # Modo proyecto (Fase 9, T1): ninguna copia lleva hook en su frontmatter, comprobado sobre los bytes que se van a escribir (con alias,
    # planes y nivel ya aplicados). Un frontmatter ilegible tambien detiene: exit 1 antes de escribir, tambien en -DryRun.
    if ($ProjectMode) {
        foreach ($rel in $manifest.Order) {
            $copyHasHooks = $true
            try { $copyHasHooks = Test-FrontmatterHasHooks $outBytes[$rel] } catch { $copyHasHooks = $true }
            if ($copyHasHooks) {
                Stop-Install 1 ('error: la copia de ' + $rel + ' no se puede comprobar o lleva hook en su frontmatter. No se escribio nada.')
            }
        }
    }

    # Paso 3: estado previo del destino (las pruebas inyectan codigo justo despues de esta linea).
    # Ni -Target ni el estado pueden ser puntos de reanalisis. Un estado ilegible, invalido o de un
    # schema no reconocido se trata como ausente: aviso a stderr, no se hace hash de el ni se respalda,
    # y se reescribe al final. Un estado no reconocido nunca produce ACTUALIZAR.
    $statePath = Join-Path $WriteRoot $StateName
    $badLink = Find-Reparse $ReparseRoot ($ReparsePre + $StateName)
    if ($null -ne $badLink) { Stop-Install 1 (Get-ReparseMessage $badLink) }
    if ([System.IO.Directory]::Exists($statePath)) {
        Stop-Install 1 ('error: el estado ' + (Format-Safe $statePath) + ' es una carpeta, no un archivo.')
    }
    # Fase 9 (T1): en modo proyecto el puntero no se escribe ni se comprueba.
    $sourcePath = $null
    $sourceBytes = $null
    $sourceHash = $null
    $sourceExists = $false
    $sourceNeedsWrite = $false
    if (-not $ProjectMode) {
        # Puntero al clon (Fase 8, T3): igual que el estado, una carpeta o un punto de reanalisis en su ruta es exit 1 antes de
        # escribir nada, tambien con -DryRun. Los bytes se calculan ya: una ruta imposible tambien falla antes de escribir.
        $sourcePath = Join-Path $TargetFull $SourceName
        $badLink = Find-Reparse $TargetFull $SourceName
        if ($null -ne $badLink) { Stop-Install 1 (Get-ReparseMessage $badLink) }
        if ([System.IO.Directory]::Exists($sourcePath)) {
            Stop-Install 1 ('error: el puntero ' + (Format-Safe $sourcePath) + ' es una carpeta, no un archivo.')
        }
        $sourceBytes = ConvertTo-SourceBytes $Source
        $sourceHash = Get-Sha256Hex $sourceBytes
        # Hay que escribir el puntero si no existe o si su contenido no es exactamente $sourceBytes. Lectura acotada y exacta, sin
        # tope fijo: se abre una vez, solo si no es un enlace; si su tamano no es el esperado ya difiere sin leerlo, y si lo es se
        # leen como mucho el tamano esperado mas un byte y se comparan uno a uno (un puntero legitimo de ruta larga no se reescribe
        # en cada corrida, y uno enorme nunca se lee entero). Un enlace, un error de lectura o cualquier otra duda cuentan como 'difiere'.
        $sourceExists = [System.IO.File]::Exists($sourcePath)
        $sourceNeedsWrite = $true
        if ($sourceExists) {
            try {
                if ($null -eq (Find-Reparse $TargetFull $SourceName)) {
                    $fsSource = [System.IO.File]::Open($sourcePath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
                    try {
                        if ($fsSource.Length -eq $sourceBytes.Length) {
                            $sourceBuf = New-Object byte[] ($sourceBytes.Length + 1)
                            $sourceTotal = 0
                            while ($sourceTotal -lt $sourceBuf.Length) {
                                $sourceRead = $fsSource.Read($sourceBuf, $sourceTotal, $sourceBuf.Length - $sourceTotal)
                                if ($sourceRead -le 0) { break }
                                $sourceTotal += $sourceRead
                            }
                            if ($sourceTotal -eq $sourceBytes.Length) {
                                $sourceNeedsWrite = $false
                                for ($i = 0; $i -lt $sourceTotal; $i++) {
                                    if ($sourceBuf[$i] -ne $sourceBytes[$i]) { $sourceNeedsWrite = $true; break }
                                }
                            }
                        }
                    }
                    finally {
                        $fsSource.Dispose()
                    }
                }
            }
            catch {
                $sourceNeedsWrite = $true
            }
        }
        # Si hay que reescribirlo, se exige que se pueda, como el estado: solo lectura o bloqueado es exit 1 antes de escribir
        # (tambien con -DryRun). Un puntero ya correcto de solo lectura no es problema: no hay nada que escribir.
        if ($sourceExists -and $sourceNeedsWrite) {
            if (Test-IsReadOnly $sourcePath) {
                Stop-Install 1 ('error: el puntero ' + (Format-Safe $sourcePath) + ' es de solo lectura (no escribible). No se escribio nada.')
            }
            $problem = Get-OpenProblem $sourcePath
            if ($null -ne $problem) {
                Stop-Install 1 ('error: el puntero ' + (Format-Safe $sourcePath) + ' esta bloqueado o no se puede escribir (' + $problem + '). No se escribio nada.')
            }
        }
    }
    $prev = $null
    $stateExists = [System.IO.File]::Exists($statePath)
    $stateDestHash = $null
    if ($stateExists) {
        try {
            $script:StrictProjectState = $ProjectMode
            if ($ProjectMode) { $script:StrictProjectRoles = @($manifest.Order) }
            $prev = Read-State $statePath $fullManifestOrder
            $stateDestHash = Get-Sha256Hex (ConvertTo-CanonicalBytes $prev.Bytes)
        }
        catch {
            $prev = $null
            $stateDestHash = $null
            # En modo proyecto el estado es entrada no confiable: el aviso lleva un motivo fijo, nunca el texto de la causa.
            if ($ProjectMode) { $stateReason = 'motivo no mostrado en modo proyecto' } else { $stateReason = Get-ErrorText $_ }
            Write-Err ('aviso: ' + (Format-Safe $statePath) + ' no se pudo leer o no es valido (' +
                $stateReason + '). Se trata como ausente: no se respalda.')
        }
    }
    # Nivel de la instalacion previa, solo para informar (linea "Nivel anterior:"): hay estado valido y todas sus
    # entradas dicen el mismo nivel (asi lo escribe este instalador). Un estado ausente, no valido o con niveles
    # mezclados no tiene nivel anterior. No interviene en la clasificacion.
    $prevLevel = $null
    if ($null -ne $prev) {
        $prevLevels = @{}
        foreach ($rel in $prev.Order) { $prevLevels[[string]$prev.Levels[$rel]] = $true }
        if ($prevLevels.Count -eq 1) { $prevLevel = [int]@($prevLevels.Keys)[0] }
    }
    # Lo escrito segun el estado, por ruta de destino (Fase 4): la clasificacion pregunta "el estado afirma que en
    # ESTA ruta escribimos estos bytes". Con los esquemas 1 y 2 el destino es la ruta del rol: es Written. El
    # destino actual de cada rol es $destRel[$rel]: su ruta, o agents/<alias>.md si el rol tiene alias.
    $prevByDest = New-Object 'System.Collections.Generic.Dictionary[string,string]' ([System.StringComparer]::Ordinal)
    if ($null -ne $prev) {
        foreach ($rel in $prev.Order) { $prevByDest[$prev.Dest[$rel]] = $prev.Written[$rel] }
    }

    # Paso 4: clasificar.
    $rows = New-Object System.Collections.Generic.List[object]
    $counts = @{ NUEVO = 0; IGUAL = 0; ACTUALIZAR = 0; MODIFICADO = 0; HUERFANO = 0 }
    foreach ($rel in $manifest.Order) {
        # $rel es el rol; la ruta de destino ($destPath) es lo unico que se mira en el disco.
        $destPath = $destRel[$rel]
        $dest = ConvertTo-LocalPath $WriteRoot $destPath
        $badLink = Find-Reparse $ReparseRoot ($ReparsePre + $destPath)
        if ($null -ne $badLink) { Stop-Install 1 (Get-ReparseMessage $badLink) }
        $parts = $destPath.Split('/')
        $cur = $WriteRoot
        for ($i = 0; $i -lt $parts.Length - 1; $i++) {
            $cur = Join-Path $cur $parts[$i]
            if ([System.IO.File]::Exists($cur)) {
                Stop-Install 1 ('error: ' + (Format-Safe $cur) + ' es un archivo y deberia ser una carpeta.')
            }
        }
        if ([System.IO.Directory]::Exists($dest)) {
            Stop-Install 1 ('error: el destino ' + (Format-Safe $dest) + ' es una carpeta, no un archivo.')
        }
        $destHash = $null
        if (-not [System.IO.File]::Exists($dest)) {
            $state = 'NUEVO'
        }
        else {
            # Modo proyecto (Fase 9, T1): un destino de mas de 1 MiB no es un agente: no se lee entero (exit 1, motivo fijo).
            if ($ProjectMode -and (New-Object System.IO.FileInfo $dest).Length -gt 1048576) {
                Stop-Install 1 ('error: destino demasiado grande (mas de 1048576 bytes): ' + (Format-Safe $dest) + '. No se escribio nada.')
            }
            try {
                $destHash = Get-CanonicalHash $dest
            }
            catch {
                Stop-Install 1 ('error: no se pudo leer el destino ' + (Format-Safe $dest) + ' (' + (Get-ErrorText $_) + '). No se escribio nada en el destino.')
            }
            if ($destHash -ceq $outHash[$rel]) {
                $state = 'IGUAL'
            }
            elseif ($null -ne $prev -and $prevByDest.ContainsKey($destPath) -and ($prevByDest[$destPath] -ceq $destHash)) {
                $state = 'ACTUALIZAR'
            }
            else {
                $state = 'MODIFICADO'
            }
        }
        $counts[$state]++
        $rows.Add(@{ State = $state; Path = $rel; Dest = $destPath; DestHash = $destHash })
    }
    # Huerfano: destino del estado previo que ya no es destino actual de ningun rol del manifiesto (con los esquemas
    # 1 y 2 y sin alias, ruta del estado que no esta en el manifiesto). Solo se informa (nunca se abre, respalda ni
    # borra): no tiene rol (Path = $null) y Dest es la ruta del archivo. Es huerfano por cambio de nombre
    # (RenamedTo = destino actual del rol) si el rol de la entrada previa sigue en el manifiesto: su archivo no dejo
    # de existir en el manifiesto, solo cambio de ruta (alias nuevo, cambiado o quitado). Si no, es un huerfano
    # clasico.
    if ($null -ne $prev) {
        $currentDests = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::Ordinal)
        foreach ($rel in $manifest.Order) { [void]$currentDests.Add($destRel[$rel]) }
        foreach ($rel in $prev.Order) {
            $prevDest = $prev.Dest[$rel]
            if (-not $currentDests.Contains($prevDest)) {
                $counts['HUERFANO']++
                $renamedTo = $null
                if ($destRel.ContainsKey($rel)) { $renamedTo = $destRel[$rel] }
                else {
                    # Nombre anterior (Fase 6): agents/<viejo>.md con <viejo> en $LegacyRoles es el archivo de un agente que
                    # hoy se llama <nuevo>: mismo tratamiento que un cambio de alias (aviso por stderr; nunca se toca).
                    if ($rel.StartsWith('agents/', [System.StringComparison]::Ordinal) -and $rel.EndsWith('.md', [System.StringComparison]::Ordinal) -and $rel.Length -gt 10) {
                        $legacyNew = Get-LegacyNewName $rel.Substring(7, $rel.Length - 10)
                        if ($null -ne $legacyNew -and $destRel.ContainsKey('agents/' + $legacyNew + '.md')) {
                            $renamedTo = $destRel['agents/' + $legacyNew + '.md']
                        }
                    }
                }
                $rows.Add(@{ State = 'HUERFANO'; Path = $null; Dest = $prevDest; RenamedTo = $renamedTo })
            }
        }
    }

    # Que hay que escribir y respaldar. Primero el hook: ningun agente con hooks: puede quedar
    # instalado sin su guarda.
    $hookPath = 'hooks/agent_guard.py'
    $writeRows = New-Object System.Collections.Generic.List[object]
    foreach ($row in $rows) {
        if ($row.Path -ceq $hookPath -and ($row.State -ceq 'NUEVO' -or $row.State -ceq 'ACTUALIZAR' -or $row.State -ceq 'MODIFICADO')) {
            $writeRows.Add($row)
        }
    }
    foreach ($row in $rows) {
        if ($row.Path -cne $hookPath -and ($row.State -ceq 'NUEVO' -or $row.State -ceq 'ACTUALIZAR' -or $row.State -ceq 'MODIFICADO')) {
            $writeRows.Add($row)
        }
    }
    $stateBytes = ConvertTo-StateBytes $manifest $outHash $level $destRel
    $stateHash = Get-Sha256Hex $stateBytes
    # Un estado ilegible o invalido deja $stateDestHash en $null: se reescribe y no se respalda.
    $stateNeedsWrite = (-not $stateExists) -or ($stateDestHash -cne $stateHash)

    $backupItems = New-Object System.Collections.Generic.List[object]
    foreach ($row in $writeRows) {
        if ($row.State -ceq 'ACTUALIZAR' -or $row.State -ceq 'MODIFICADO') {
            $backupItems.Add(@{ Rel = $row.Dest; From = (ConvertTo-LocalPath $WriteRoot $row.Dest); Hash = $row.DestHash })
        }
    }
    if ($stateExists -and $null -ne $stateDestHash -and $stateNeedsWrite) {
        $backupItems.Add(@{ Rel = $StateName; From = $statePath; Hash = $stateDestHash })
    }
    # Paso 5: mostrar el plan.
    Write-Out ('Destino: ' + (Format-Safe $WriteRoot))
    if ($ProjectMode) {
        Write-Out ('Proyecto: nivel ' + $level + ' (' + $ConfigName + ' del proyecto)')
    }
    elseif ($levelFromFile) {
        Write-Out ('Nivel: ' + $level + ' (' + $ConfigName + ')')
    }
    else {
        Write-Out ('Nivel: ' + $level + ' (por defecto; no hay ' + $ConfigName + ')')
    }
    if ($null -ne $prevLevel -and $prevLevel -ne $level) {
        Write-Out ('Nivel anterior: ' + $prevLevel)
    }
    foreach ($aliasItem in $aliasEffective) {
        Write-Out ('Alias: ' + $aliasItem.Role + ' -> ' + $aliasItem.Alias + ' (agents/' + $aliasItem.Alias + '.md)')
    }
    # Carpeta de planes (Fase 5): el valor ya paso la validacion (alfabeto cerrado, 64 caracteres como mucho) y ya se aplico a los
    # textos (bloque Planes); aqui solo se muestra, escapado como el resto de lo que sale por pantalla.
    if ($null -ne $plansEffective) {
        Write-Out ('Planes: ' + (Format-Safe $plansEffective))
    }
    if ($backupItems.Count -gt 0) { Write-Out ('Respaldo: ' + (Format-Safe $BackupFull)) }
    if ($DryRun) { Write-Out 'Modo: -DryRun (no se escribe nada)' }
    # Modo proyecto (Fase 9, T1): tope de filas HUERFANO impresas (defensa en profundidad: el estado de proyecto ya admite como mucho 12 entradas).
    $orphanSeen = 0
    foreach ($row in $rows) {
        if ($ProjectMode -and $row.State -ceq 'HUERFANO') {
            $orphanSeen++
            if ($orphanSeen -gt 20) { continue }
        }
        Write-Out ($row.State.PadRight(10) + '  ' + $row.Dest)
    }
    if ($orphanSeen -gt 20) { Write-Out ('... y ' + ($orphanSeen - 20) + ' HUERFANO mas') }
    Write-Out ('Resumen: NUEVO=' + $counts['NUEVO'] + ' IGUAL=' + $counts['IGUAL'] +
        ' ACTUALIZAR=' + $counts['ACTUALIZAR'] + ' MODIFICADO=' + $counts['MODIFICADO'] +
        ' HUERFANO=' + $counts['HUERFANO'])
    foreach ($adjustLine in $adjustLines) { Write-Out $adjustLine }
    if ($ProjectMode -and $projectExcluded.Count -gt 0) {
        # Roles excluidos por llevar hooks:, con su alias si lo tienen (el nombre con el que el agente existe en la global).
        $guardShown = New-Object System.Collections.Generic.List[string]
        foreach ($guardRole in $projectExcluded) {
            $guardShownName = $guardRole
            foreach ($aliasPick in $aliasEffective) {
                if (Test-OrdinalEqual $aliasPick.Role $guardRole) { $guardShownName = $aliasPick.Alias }
            }
            $guardShown.Add($guardShownName)
        }
        Write-Out ('Agente con guarda (' + ($guardShown -join ', ') + '): usa el nivel global (no se copia al proyecto: los hooks: de una copia de proyecto no se ejecutan).')
    }
    # La nota habla de archivos que ya no estan en el manifiesto: solo vale para un huerfano clasico. Uno por cambio de
    # nombre (RenamedTo) tiene su aviso por stderr; con solo de esos la nota seria falsa y no se imprime.
    $classicOrphans = 0
    foreach ($row in $rows) {
        if ($row.State -ceq 'HUERFANO' -and $null -eq $row.RenamedTo) { $classicOrphans++ }
    }
    if ($classicOrphans -gt 0) {
        Write-Out 'nota: los HUERFANO los instalo una version anterior y ya no estan en el manifiesto. No se borran.'
    }
    # Aviso del huerfano por cambio de nombre (uno por archivo que sigue en el destino): solo se comprueba que exista,
    # nunca se abre, respalda ni borra. No cambia el codigo de salida. Mismo texto en -DryRun y en la corrida real.
    foreach ($row in $rows) {
        if ($row.State -ceq 'HUERFANO' -and $null -ne $row.RenamedTo) {
            if ([System.IO.File]::Exists((ConvertTo-LocalPath $WriteRoot $row.Dest))) {
                Write-Err ('aviso: ' + (Format-Safe $row.Dest) + ' es el nombre anterior de ' + (Format-Safe $row.RenamedTo) +
                    ' y sigue en el destino: no se borra. Mientras exista hay dos agentes activos con descripciones casi' +
                    ' iguales y la delegacion puede elegir cualquiera. Quitalo a mano si ya no lo usas.')
            }
        }
    }

    if ($counts['MODIFICADO'] -gt 0 -and -not $Force) {
        $mod = @($rows | Where-Object { $_.State -eq 'MODIFICADO' } | ForEach-Object { $_.Dest })
        # Un MODIFICADO en una ruta con alias (destino distinto del rol) puede ser un agente del usuario con ese nombre.
        $aliasHint = ''
        foreach ($row in $rows) {
            if ($row.State -ceq 'MODIFICADO' -and $row.Dest -cne $row.Path) {
                $aliasHint = "`nSi el archivo es un agente tuyo con el mismo nombre que un alias, elige otro alias."
            }
        }
        if ($ProjectMode) {
            Stop-Install 3 ("error: hay archivos del proyecto distintos de la copia de SyncLayer (MODIFICADO):`n  " + ($mod -join "`n  ") +
                "`nNo se escribio nada. Un archivo del proyecto con ese nombre no es una copia de SyncLayer: renombra el tuyo o borra la copia a mano;" +
                " el instalador no lo pisa sin -Force (con -Force se respalda lo que se sobrescribe, junto a -Target).")
        }
        Stop-Install 3 ("error: hay cambios locales en el destino (MODIFICADO):`n  " + ($mod -join "`n  ") +
            "`nNo se escribio nada. Opciones: lleva el cambio al repositorio (regla de copia inversa del README)" +
            " o repite con -Force (se respalda lo que se sobrescribe)." + $aliasHint +
            "`nSi cambiaste model: o effort: a mano, usa synclayer-config.json.")
    }

    # Destino no escribible: archivo de solo lectura que hay que reemplazar (o el estado). Exit 1 en ambos modos.
    foreach ($row in $writeRows) {
        if ($row.State -cne 'NUEVO') {
            $d = ConvertTo-LocalPath $WriteRoot $row.Dest
            if (Test-IsReadOnly $d) {
                Stop-Install 1 ('error: el destino ' + (Format-Safe $d) + ' es de solo lectura (no escribible). No se escribio nada.')
            }
        }
    }
    if ($stateExists -and $stateNeedsWrite -and (Test-IsReadOnly $statePath)) {
        Stop-Install 1 ('error: el estado ' + (Format-Safe $statePath) + ' es de solo lectura (no escribible). No se escribio nada.')
    }

    # Archivo o estado a reemplazar bloqueado por otro proceso o sin permiso de escritura (ACL): se
    # detecta ahora, antes de escribir. Exit 1 en ambos modos; el exit 4 queda para fallos al escribir.
    foreach ($row in $writeRows) {
        if ($row.State -cne 'NUEVO') {
            $d = ConvertTo-LocalPath $WriteRoot $row.Dest
            $problem = Get-OpenProblem $d
            if ($null -ne $problem) {
                Stop-Install 1 ('error: el destino ' + (Format-Safe $d) + ' esta bloqueado o no se puede escribir (' + $problem + '). No se escribio nada.')
            }
        }
    }
    if ($stateExists -and $stateNeedsWrite) {
        $problem = Get-OpenProblem $statePath
        if ($null -ne $problem) {
            Stop-Install 1 ('error: el estado ' + (Format-Safe $statePath) + ' esta bloqueado o no se puede escribir (' + $problem + '). No se escribio nada.')
        }
    }

    # Un respaldo nunca se pisa: si algo ya existe en la ruta de respaldo, exit 1 (tambien en -DryRun).
    if ($backupItems.Count -gt 0) {
        $walkB = $BackupFull
        while (-not [string]::IsNullOrEmpty($walkB)) {
            if ([System.IO.File]::Exists($walkB)) {
                Stop-Install 1 ('error: -BackupDir o una carpeta que lo contiene es un archivo: ' + (Format-Safe $walkB))
            }
            $walkB = [System.IO.Path]::GetDirectoryName($walkB)
        }
        foreach ($item in $backupItems) {
            $badLink = Find-Reparse $BackupFull $item.Rel
            if ($null -ne $badLink) { Stop-Install 1 (Get-ReparseMessage $badLink) }
            $bpath = ConvertTo-LocalPath $BackupFull $item.Rel
            if ([System.IO.File]::Exists($bpath) -or [System.IO.Directory]::Exists($bpath)) {
                Stop-Install 1 ('error: ya existe el respaldo ' + (Format-Safe $bpath) + '. No se pisa; usa otro -BackupDir.')
            }
        }
        # Un respaldo va siempre en una carpeta NUEVA, aunque este vacia: el nombre por defecto lleva
        # fecha y hora y es predecible, y una carpeta ya existente pudo crearla otro con permisos propios.
        if ([System.IO.Directory]::Exists($BackupFull)) {
            Stop-Install 1 ('error: ya existe el respaldo ' + (Format-Safe $BackupFull) + '. El respaldo debe ir en una carpeta nueva; usa otro -BackupDir.')
        }
    }

    if ($DryRun) {
        exit 0
    }

    $written = New-Object System.Collections.Generic.List[string]
    $backupMade = $false

    # Falla la copia, la verificacion o el estado: exit 4, informa y no deshace nada.
    function Stop-CopyFailed([string]$Message) {
        $lines = 'error: ' + $Message
        if ($written.Count -gt 0) {
            $lines += "`nEscrito hasta ahora (no se deshace):`n  " + ($written -join "`n  ")
        }
        else {
            $lines += "`nNo se escribio ningun archivo del destino."
        }
        if ($backupMade) {
            $lines += "`nRespaldo de lo sobrescrito: " + (Format-Safe $BackupFull)
        }
        $lines += "`nNo se actualizo el estado " + $StateName + ". No hay rollback: corrige la causa y repite la instalacion (es segura)."
        Stop-Install 4 $lines
    }

    # Paso 6: respaldar y verificar (las pruebas inyectan codigo justo despues de esta linea).
    # Primero se leen y verifican TODOS los originales; el primer respaldo se crea despues.
    $backupData = New-Object System.Collections.Generic.List[object]
    foreach ($item in $backupItems) {
        try {
            $orig = [System.IO.File]::ReadAllBytes($item.From)
        }
        catch {
            Stop-Install 1 ('error: no se pudo leer ' + (Format-Safe $item.From) + ' para respaldarlo (' + (Get-ErrorText $_) + '). No se escribio nada en el destino.')
        }
        if ((Get-Sha256Hex (ConvertTo-CanonicalBytes $orig)) -cne $item.Hash) {
            Stop-Install 1 ('error: ' + (Format-Safe $item.Rel) + ' cambio en el destino durante la ejecucion. No se escribio nada en el destino; repite.')
        }
        $backupData.Add(@{ Item = $item; Bytes = $orig })
    }
    foreach ($bd in $backupData) {
        $item = $bd.Item
        $orig = $bd.Bytes
        # Se vuelve a comprobar justo antes de escribir: algo pudo convertirse en enlace tras clasificar.
        $badLink = Find-Reparse $BackupFull $item.Rel
        if ($null -ne $badLink) { Stop-Install 1 (Get-ReparseMessage $badLink) }
        # El primer respaldo exige una carpeta nueva (se vuelve a comprobar justo antes de crearla). Un
        # mkdir exclusivo no existe sin P/Invoke: queda una ventana minima, pero CreateNew por archivo
        # impide pisar un respaldo existente.
        if (-not $backupMade -and [System.IO.Directory]::Exists($BackupFull)) {
            Stop-Install 1 ('error: ya existe el respaldo ' + (Format-Safe $BackupFull) + '. El respaldo debe ir en una carpeta nueva; usa otro -BackupDir.')
        }
        # Carpeta de respaldo ya comprobada (las pruebas inyectan una carrera justo despues de esta linea).
        $bpath = ConvertTo-LocalPath $BackupFull $item.Rel
        try {
            [void][System.IO.Directory]::CreateDirectory([System.IO.Path]::GetDirectoryName($bpath))
            $backupMade = $true
            Write-NewFile $bpath $orig
        }
        catch {
            Stop-Install 1 ('error: no se pudo crear el respaldo ' + (Format-Safe $bpath) + ' (' + (Get-ErrorText $_) +
                '). Si ya existia, no se pisa: usa otro -BackupDir. No se escribio nada en el destino.')
        }
        if ((Get-Sha256Hex ([System.IO.File]::ReadAllBytes($bpath))) -cne (Get-Sha256Hex $orig)) {
            Stop-Install 1 ('error: el respaldo de ' + (Format-Safe $item.Rel) + ' no coincide con el original. No se escribio nada en el destino.')
        }
        Write-Out ('Respaldado: ' + $item.Rel)
    }

    # Paso 7: copiar los bytes de salida (las pruebas inyectan codigo justo despues de esta linea).
    # Son los canonicos ya verificados en memoria (o con alias), o su renderizado por nivel; cada uno se verifica al instante.
    foreach ($row in $writeRows) {
        # $rel es el rol (bytes y hash esperados); $destPath, la ruta de destino donde se escribe.
        $rel = $row.Path
        $destPath = $row.Dest
        $dest = ConvertTo-LocalPath $WriteRoot $destPath
        $existing = ($row.State -cne 'NUEVO')
        try {
            # TOCTOU basico: el punto de reanalisis se vuelve a comprobar justo antes de escribir cada archivo.
            $badLink = Find-Reparse $ReparseRoot ($ReparsePre + $destPath)
            if ($null -ne $badLink) { throw (Get-ReparseText $badLink) }
            if ($existing -and ((Get-CanonicalHash $dest) -cne $row.DestHash)) {
                throw 'el archivo cambio en el destino despues de clasificarlo'
            }
            # Ultimo punto de escritura (las pruebas inyectan una carrera justo antes de esta linea).
            Write-Atomic $dest $outBytes[$rel] $existing
            $written.Add($destPath)
            # La carrera no se cierra: si un enlace aparecio tras la comprobacion, el archivo ya pudo ir
            # fuera. Se detecta y se informa (exit 4); no se deshace.
            $badLink = Find-Reparse $ReparseRoot ($ReparsePre + $destPath)
            if ($null -ne $badLink) { throw ((Get-ReparseText $badLink) + ' Aparecio mientras se escribia: el archivo pudo escribirse fuera del destino; revisalo.') }
            Write-Out ('Copiado: ' + $destPath)
            if ((Get-CanonicalHash $dest) -cne $outHash[$rel]) {
                throw ('el hash del archivo escrito no coincide con ' + $verifyWhat)
            }
        }
        catch {
            Stop-CopyFailed ('fallo la copia de ' + $destPath + ': ' + (Get-ErrorText $_))
        }
    }

    # Paso 8: verificar el destino (las pruebas inyectan fallos justo despues de esta linea).
    # $written lleva rutas de destino; el hash esperado es el del rol que se escribio en cada una.
    $roleByDest = New-Object 'System.Collections.Generic.Dictionary[string,string]' ([System.StringComparer]::Ordinal)
    foreach ($rel in $manifest.Order) { $roleByDest[$destRel[$rel]] = $rel }
    $badDest = New-Object System.Collections.Generic.List[string]
    foreach ($destPath in $written) {
        $dest = ConvertTo-LocalPath $WriteRoot $destPath
        try {
            $badLink = Find-Reparse $ReparseRoot ($ReparsePre + $destPath)
            if ($null -ne $badLink) {
                $badDest.Add($destPath + ' (' + (Get-ReparseText $badLink) + ')')
            }
            elseif ((Get-CanonicalHash $dest) -cne $outHash[$roleByDest[$destPath]]) { $badDest.Add($destPath) }
        }
        catch {
            $badDest.Add($destPath + ' (no se pudo leer)')
        }
    }
    if ($badDest.Count -gt 0) {
        Stop-CopyFailed ("la verificacion posterior fallo:`n  " + ($badDest -join "`n  "))
    }
    if ($written.Count -gt 0) {
        Write-Out ('Verificado: ' + $written.Count + ' archivo(s) escritos coinciden con ' + $verifyWhat + '.')
    }

    # Paso 9: estado, solo si todo lo anterior paso.
    if ($stateNeedsWrite) {
        try {
            $badLink = Find-Reparse $ReparseRoot ($ReparsePre + $StateName)
            if ($null -ne $badLink) { throw (Get-ReparseText $badLink) }
            # Ultimo punto de escritura del estado (las pruebas inyectan una carrera justo antes de esta linea).
            Write-Atomic $statePath $stateBytes $stateExists
            $badLink = Find-Reparse $ReparseRoot ($ReparsePre + $StateName)
            if ($null -ne $badLink) { throw ((Get-ReparseText $badLink) + ' Aparecio mientras se escribia: el estado pudo escribirse fuera del destino; revisalo.') }
            if ((Get-CanonicalHash $statePath) -cne $stateHash) { throw 'el estado escrito no coincide' }
        }
        catch {
            Stop-CopyFailed ('no se pudo escribir ' + $StateName + ': ' + (Get-ErrorText $_))
        }
        Write-Out ('Estado: ' + $StateName + ' actualizado.')
    }

    # Origen: puntero al clon, solo en una instalacion real y solo si su contenido difiere (no se respalda: es derivado).
    if ($sourceNeedsWrite) {
        $sourceMaybeWritten = $false
        try {
            $badLink = Find-Reparse $TargetFull $SourceName
            if ($null -ne $badLink) { throw (Get-ReparseText $badLink) }
            # Segunda comprobacion del origen (TOCTOU): la primera corrio al arrancar; el puntero es lo ultimo que se escribe y no lleva una ruta que haya dejado de ser valida.
            $sourceRecheck = Get-SourceProblem $Source
            if ($null -eq $sourceRecheck) { $sourceRecheck = Get-SourceDiskProblem $Source }
            if ($null -ne $sourceRecheck) { throw 'el origen dejo de ser valido durante la instalacion' }
            Write-Atomic $sourcePath $sourceBytes $sourceExists
            $sourceMaybeWritten = $true
            $badLink = Find-Reparse $TargetFull $SourceName
            if ($null -ne $badLink) { throw ((Get-ReparseText $badLink) + ' Aparecio mientras se escribia: el puntero pudo escribirse fuera del destino; revisalo.') }
            if ((Get-CanonicalHash $sourcePath) -cne $sourceHash) { throw 'el puntero escrito no coincide' }
        }
        catch {
            # Solo hechos conocidos: lo que esta corrida escribio y si el puntero pudo haber llegado a escribirse.
            if ($written.Count -gt 0) { $wroteText = 'se escribieron ' + $written.Count + ' archivo(s) del destino' } else { $wroteText = 'no se escribio ningun archivo del destino' }
            if ($stateNeedsWrite) { $stateText = 'el estado ' + $StateName + ' se actualizo' } else { $stateText = 'el estado ' + $StateName + ' ya estaba al dia' }
            if ($sourceMaybeWritten) { $pointerText = 'El puntero pudo haberse escrito (en el destino o fuera de el): revisalo.' } else { $pointerText = 'El puntero no se escribio.' }
            Stop-Install 4 ('error: no se pudo escribir ' + $SourceName + ': ' + (Get-ErrorText $_) +
                "`nRevisa los atributos y permisos de " + $SourceName + '. En esta corrida ' + $wroteText + ' y ' + $stateText + '. ' + $pointerText +
                ' Los comandos sl no funcionaran hasta que el puntero se pueda escribir.')
        }
        Write-Out ('Origen: ' + $SourceName + ' actualizado.')
    }

    # Paso 10: mensaje final.
    Write-Out ('Instalacion terminada: escritos=' + $written.Count + ' IGUAL=' + $counts['IGUAL'] + '.')
    if ($backupMade) {
        Write-Out ('Respaldo de lo sobrescrito: ' + (Format-Safe $BackupFull))
    }
    if ($written.Count -gt 0 -and $ProjectMode) {
        Write-Out 'Recordatorio: reinicia las sesiones de Claude Code abiertas en este proyecto; no ven agentes nuevos o modificados.'
        Write-Out 'Recordatorio: decide si versionas estos archivos del proyecto: SyncLayer no escribe .gitignore ni toca .git. Para no versionarlos, anade a .gitignore (la primera linea tambien cubre los agentes propios que tengas en esa carpeta):'
        Write-Out '  .claude/agents/'
        Write-Out '  .claude/synclayer-config.json'
        Write-Out '  .claude/synclayer-manifest.json'
        Write-Out 'Recordatorio: no hay sincronizacion automatica; si cambian el repositorio, los alias o la carpeta de planes, repite la instalacion del proyecto.'
    }
    if ($written.Count -gt 0 -and -not $ProjectMode) {
        Write-Out 'Recordatorio: reinicia las sesiones de Claude Code abiertas; no ven agentes nuevos o modificados.'
        Write-Out 'Recordatorio: este instalador no toca settings.json ni CLAUDE.md; ~/.claude/CLAUDE.md debe apuntar a ~/.claude/rules/agentes.md.'
        Write-Out 'Recordatorio: no hay sincronizacion automatica; repite la instalacion cuando cambien los archivos del repositorio.'
    }
    # Fase 9 (T1): los avisos de hooks: y de ~/.claude no aplican al modo proyecto (las copias no llevan hooks:).
    if (-not $ProjectMode) {
        $defaultTarget = (Join-Path $HOME '.claude').TrimEnd('\', '/')
        if ($TargetFull.TrimEnd('\', '/') -ine $defaultTarget) {
            Write-Err 'aviso: -Target no es ~/.claude y los hooks: de los agentes apuntan a $HOME/.claude/hooks/agent_guard.py.'
        }
        # $HOME del shell que lance el hook: el aviso dice que copia de agent_guard.py correra en cada caso.
        $envHome = [System.Environment]::GetEnvironmentVariable('HOME')
        if (-not [string]::IsNullOrEmpty($envHome)) {
            $envHomeNorm = $envHome.Replace('/', '\').TrimEnd('\')
            $psHomeNorm = ([string]$HOME).Replace('/', '\').TrimEnd('\')
            if ($envHomeNorm -ine $psHomeNorm) {
                Write-Err ('aviso: la variable de entorno HOME (' + (Format-Safe $envHome) + ') difiere de $HOME de PowerShell (' + (Format-Safe ([string]$HOME)) +
                    '). Los hooks: de los agentes usan $HOME del shell que los lanza: un shell con HOME=' + (Format-Safe $envHome) +
                    ' correra ' + (Format-Safe $envHome) + '/.claude/hooks/agent_guard.py y uno con $HOME=' + (Format-Safe ([string]$HOME)) +
                    ' correra ' + (Format-Safe ([string]$HOME)) + '/.claude/hooks/agent_guard.py. Esta instalacion escribio en ' + (Format-Safe $TargetFull) + '.')
            }
        }
        # Quien pueda escribir agent_guard.py cambia lo que corre antes de cada llamada de herramienta.
        $hookDest = ConvertTo-LocalPath $TargetFull $hookPath
        if ([System.IO.File]::Exists($hookDest)) {
            $foreign = Get-ForeignWriteAces $hookDest
            if ($foreign.Count -gt 0) {
                Write-Err ('aviso: ' + (Format-Safe $hookDest) + ' tiene permisos de escritura explicitos para otras cuentas (SID: ' + ($foreign -join ', ') +
                    '). Quien lo pueda escribir cambia lo que se ejecuta antes de cada llamada de herramienta. Revisa los permisos con icacls.')
            }
        }
    }
    exit 0
}
catch {
    Write-Err ('error: ' + (Get-ErrorText $_))
    exit 1
}
