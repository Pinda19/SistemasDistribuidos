param([switch]$Conservar, [switch]$SoloLaboratorio, [switch]$SoloProyecto)
# PowerShell 5.1 / 7, Docker Desktop con contenedores Linux.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$marca = (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + ([guid]::NewGuid().ToString('N').Substring(0,6))
$prefijo = "rs16-$($marca.ToLower().Replace('_','-'))"
$dir = Join-Path $PSScriptRoot "evidencias/$marca"
New-Item -ItemType Directory -Force $dir | Out-Null
$log = Join-Path $dir 'pruebas.txt'
$casos = New-Object System.Collections.Generic.List[object]
$medidas = New-Object System.Collections.Generic.List[object]
$lideres = New-Object System.Collections.Generic.List[object]
$stacks = New-Object System.Collections.Generic.List[object]
$variables = @('COMPOSE_PROFILES','VECES','PAUSA','SIN_LOCK','ARRIENDO','CERCA','CONGELAR_EN','CONGELAR_SEG','PUERTO_HTTP','PUERTO_RABBIT','TRABAJO_SEG','ACK_DEMORA','PAUSA_CONFIRMAR')
$previas = @{}
foreach ($v in $variables) { $previas[$v] = [Environment]::GetEnvironmentVariable($v,'Process') }
$nl = [Environment]::NewLine
function Log([string]$s) {
    $linea = "$(Get-Date -Format o) $s"
    Add-Content -LiteralPath $log -Value $linea -Encoding UTF8
    Write-Host $linea
}
function D([string[]]$A, [switch]$Capturar, [switch]$Tolerar) {
    $ErrorActionPreference = 'Continue'
    $salida = & docker @A 2>&1
    $codigo = $LASTEXITCODE
    $texto = ($salida | ForEach-Object { "$_" }) -join $nl
    Log ("docker " + ($A -join ' ') + " -> $codigo")
    if ($texto) { Add-Content -LiteralPath $log -Value $texto -Encoding UTF8; if (!$Capturar) { Write-Host $texto } }
    if ($codigo -ne 0 -and !$Tolerar) { throw "Docker $codigo : $texto" }
    if ($Capturar) { return $texto }
}
function C([string[]]$A,[switch]$Capturar,[switch]$Tolerar) { D ($script:base + $A) -Capturar:$Capturar -Tolerar:$Tolerar }
function JSON([string]$s) {
    foreach ($linea in ($s -split '[\r\n]+')) {
        if ($linea.Trim().StartsWith('{')) {
            try { return ($linea | ConvertFrom-Json) } catch {}
        }
    }
    $i=$s.IndexOf('{'); $j=$s.LastIndexOf('}')
    if ($i -ge 0 -and $j -gt $i) { return ($s.Substring($i,$j-$i+1) | ConvertFrom-Json) }
    throw "No se recibió JSON: $s"
}
function Foto([string]$n,$e) {
    $e | ConvertTo-Json -Depth 18 | Set-Content -LiteralPath (Join-Path $dir "$n.json") -Encoding UTF8
}
function Afirmar([bool]$ok,[string]$m) { if (!$ok) { throw "ASSERT: $m" }; Log "OK: $m" }
function Esperar([scriptblock]$cond,[int]$seg=90,[string]$m='condición') {
    $fin = (Get-Date).AddSeconds($seg)
    do { try { if (& $cond) { return } } catch {}; Start-Sleep -Milliseconds 500 } while ((Get-Date) -lt $fin)
    throw "Tiempo agotado: $m"
}
function Caso([string]$n,[string]$pred,[scriptblock]$pasos) {
    Log "==== $n ===="
    Log "PREDICCIÓN: $pred"
    try {
        & $pasos
        $casos.Add([pscustomobject]@{caso=$n;resultado='OK';detalle='Aserciones correctas'})
    } catch {
        Log "FALLO: $_"
        $casos.Add([pscustomobject]@{caso=$n;resultado='FALLO';detalle="$_"})
    }
}
function Stack([string]$n,[string]$carpeta,[string]$perfil) {
    $env:COMPOSE_PROFILES=$perfil
    $script:stack="$prefijo-$n"
    $script:base=@('compose','-p',$script:stack,'--project-directory',$carpeta,'-f',(Join-Path $carpeta 'docker-compose.yml'))
    $stacks.Add(@{args=$script:base;nombre=$script:stack})
    C @('config','-q')
}
function GuardarLogs([string]$n) {
    $s=C @('logs','--no-color','--timestamps') -Capturar -Tolerar
    $s | Set-Content -LiteralPath (Join-Path $dir "$n.logs.txt") -Encoding UTF8
    return $s
}
function Apagar([string]$n) {
    $null=GuardarLogs $n
    if (!$Conservar) { C @('down','-v','--remove-orphans') -Tolerar }
}
function LabEstado { JSON (C @('exec','-T','cliente','python','estado_lab.py') -Capturar) }
function LabLider { JSON (C @('exec','-T','cliente','python','estado_lab.py','--lider') -Capturar) }
function FinWorkers {
    foreach ($w in @('worker_1','worker_2','worker_3')) {
        $id=(C @('ps','-a','-q',$w) -Capturar).Trim()
        if (!$id) { return $false }
        $s=D @('inspect','-f','{{.State.Status}} {{.State.ExitCode}}',$id) -Capturar
        if ($s.Trim() -ne 'exited 0') { return $false }
    }
    return $true
}
function Corrida([string]$n,[int]$sin,[int]$cerca,[int]$congelar,[int]$veces=20,[switch]$Caida) {
    $env:SIN_LOCK="$sin"; $env:CERCA="$cerca"; $env:CONGELAR_EN="$congelar"
    $env:VECES="$veces"; $env:ARRIENDO='3'; $env:CONGELAR_SEG='8'; $env:PAUSA='0.05'
    if ($Caida) { $env:PAUSA='0.1' }
    Stack $n $PSScriptRoot 'exclusion'
    try {
        C @('up','-d','--build','nombres','cliente','recurso','coordinador')
        Esperar { $e=LabEstado; $null -ne $e.recurso.valor -and $null -ne $e.coordinador.token } 90 'recurso y coordinador registrados'
        C @('up','-d','--no-deps','worker_1','worker_2','worker_3')
        $antes=$null; $despues=$null; $seg=$null
        if ($Caida) {
            Esperar { (LabEstado).recurso.valor -ge 5 } 60 'workers trabajando'
            Start-Sleep -Seconds 9
            $antes=LabEstado
            Foto "$n-antes-caida" $antes
            Afirmar ($antes.recurso.valor -lt 300) 'la corrida no terminó antes de la caída'
            $cron=[Diagnostics.Stopwatch]::StartNew()
            C @('kill','coordinador')
            Start-Sleep -Seconds 10
            $durante=LabEstado
            Foto "$n-durante-caida" $durante
            Afirmar ($null -ne $durante.coordinador.error) 'coordinador no responde'
            C @('start','coordinador')
            Esperar { $x=LabEstado; $null -ne $x.coordinador.token } 90 'coordinador vuelve a registrarse'
            $cron.Stop(); $seg=[math]::Round($cron.Elapsed.TotalSeconds,2)
            $despues=LabEstado
            Foto "$n-reinicio" $despues
            Afirmar ($despues.coordinador.token -ge $antes.coordinador.token) 'token recuperado desde volumen'
        }
        Esperar { FinWorkers } 240 'los tres workers terminan con código 0'
        $e=LabEstado
        Foto "$n-final" $e
        C @('exec','-T','cliente','python','ver.py')
        $medidas.Add([pscustomobject]@{corrida=$n;sin_lock=$sin;cerca=$cerca;congelar_en=$congelar;valor=$e.recurso.valor;esperado=(3*$veces);aceptadas=$e.recurso.escrituras;rechazadas=$e.recurso.rechazadas;vencidos=$e.coordinador.vencidos;token_final=$e.coordinador.token;token_antes=$antes.coordinador.token;segundos_caida_observada=$seg})
        Afirmar ($e.recurso.escrituras -eq (3*$veces)) 'todas las escrituras previstas fueron aceptadas'
        if ($sin -eq 1 -or ($congelar -gt 0 -and $cerca -eq 0)) {
            Afirmar ($e.recurso.valor -lt (3*$veces)) 'se reprodujo pérdida de actualizaciones'
        } else { Afirmar ($e.recurso.valor -eq (3*$veces)) 'contador final correcto' }
        if (!$sin -and !$congelar -and !$Caida) { Afirmar ($e.coordinador.vencidos -eq 0) 'sin arriendos vencidos' }
        if ($congelar -gt 0) { Afirmar ($e.coordinador.vencidos -ge 1) 'se venció el arriendo' }
        if ($congelar -gt 0 -and $cerca -eq 1) { Afirmar ($e.recurso.rechazadas -ge 1) 'escritura vieja rechazada y reintentada' }
        if ($Caida) {
            Afirmar ($e.coordinador.token -gt $antes.coordinador.token) 'secuencia siguió creciendo'
            $texto=GuardarLogs $n
            Afirmar ($texto -match 'coordinador NO RESPONDE') 'workers registraron la interrupción y reintento'
        }
    } finally { Apagar $n }
}
function Transicion([int]$destino,[string]$n,[scriptblock]$accion) {
    $cr=[Diagnostics.Stopwatch]::StartNew()
    & $accion
    Esperar { (LabLider).lider -eq $destino } 90 "líder $destino"
    $cr.Stop()
    $e=LabLider
    Foto "$n-lider" $e
    $lideres.Add([pscustomobject]@{evento=$n;lider=$destino;segundos_hasta_observar=[math]::Round($cr.Elapsed.TotalSeconds,2)})
    Log "Líder observado: $destino; tiempo desde el inicio del evento: $($cr.Elapsed.TotalSeconds) s"
}
function Puerto {
    $l=[System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback,0)
    $l.Start()
    try { $l.LocalEndpoint.Port } finally { $l.Stop() }
}
function HTTP([string]$ruta,[string]$metodo='GET',$datos=$null) {
    $a=@{Uri=("http://127.0.0.1:$($env:PUERTO_HTTP)"+$ruta);Method=$metodo;TimeoutSec=12}
    if ($null -ne $datos) { $a.Body=$datos|ConvertTo-Json -Compress; $a.ContentType='application/json' }
    $r=Invoke-RestMethod @a
    Log ("HTTP $metodo $ruta -> " + ($r|ConvertTo-Json -Depth 8 -Compress))
    return $r
}
function Rechazo([string]$ruta,$datos,[int[]]$codigos) {
    try { $null=HTTP $ruta POST $datos; throw 'Se esperaba rechazo' }
    catch {
        if (!$_.Exception.Response) { throw }
        Afirmar (([int]$_.Exception.Response.StatusCode) -in $codigos) "HTTP $($_.Exception.Response.StatusCode) esperado"
    }
}
function Pyro([string[]]$a,[switch]$Capturar) { C (@('exec','-T','grpc','python','comprobar.py')+$a) -Capturar:$Capturar }
function ProyectoEstado { JSON (Pyro @('estado') -Capturar) }
function Push($id,$baseRevision,$mensaje) { HTTP "$rama/commits" POST @{id_solicitud=$id;base=$baseRevision;mensaje=$mensaje} }
try {
    D @('version')
    D @('compose','version')
    if (!$SoloProyecto) {
        Caso '01_con_coordinador' '60 aceptadas, contador 60, 0 vencimientos.' { Corrida 'c1' 0 0 0 }
        Caso '02_sin_exclusion' '60 escrituras, valor menor que 60 por carrera.' { Corrida 'c2' 1 0 0 }
        Caso '03_congelado_sin_cerca' 'El arriendo vence y el escritor viejo pisa el contador.' { Corrida 'c3' 0 0 5 }
        Caso '04_congelado_con_cerca' 'El permiso viejo es rechazado y se repite hasta alcanzar 60.' { Corrida 'c4' 0 1 5 }
        Caso '05_caida_coordinador' 'Los workers reintentan; se recupera el token y se llega a 300.' { Corrida 'c5' 0 1 0 100 -Caida }
        Caso '06_bully' 'Gana 3, luego 2, vuelve 3, queda 1; sin nombres fallan nuevos clientes.' {
            Stack 'lider' $PSScriptRoot 'lider'
            $observador="$script:stack-observador"
            try {
                C @('up','-d','--build','nombres','cliente','nodo1','nodo2','nodo3')
                Transicion 3 'inicial' {}
                C @('run','-d','--no-deps','--name',$observador,'cliente','python','cliente_lider.py')
                Start-Sleep -Seconds 3
                Transicion 2 'cae3' { C @('kill','nodo3') }
                Start-Sleep -Seconds 3
                Transicion 3 'vuelve3' { C @('start','nodo3') }
                Start-Sleep -Seconds 3
                Transicion 1 'caen3y2' { C @('kill','nodo3','nodo2') }
                Start-Sleep -Seconds 3
                $uri=(JSON (C @('exec','-T','cliente','python','estado_lab.py','--uri') -Capturar)).uri
                C @('kill','nombres')
                Start-Sleep -Seconds 4
                $sin=LabLider
                Foto 'sin-nombres' $sin
                Afirmar ($null -ne $sin.error) 'un nuevo cliente no resuelve líder'
                $directo=JSON (C @('exec','-T','cliente','python','estado_lab.py','--directo',$uri) -Capturar)
                Foto 'uri-conocida' $directo
                Afirmar ($directo.lider -eq 1 -and $directo.respuesta -match 'nodo1') 'URI conocida sigue atendiendo'
                Transicion 1 'vuelve-nombres' { C @('start','nombres') }
                Start-Sleep -Seconds 3
                $obs=D @('logs','--timestamps',$observador) -Capturar
                $obs|Set-Content -LiteralPath (Join-Path $dir 'cliente_lider.txt') -Encoding UTF8
                Afirmar ($obs -match 'SIN L.DER' -and $obs -match 's sin l.der') 'cliente registró interrupciones y recuperaciones'
            } finally {
                $obs=D @('logs','--timestamps',$observador) -Capturar -Tolerar
                $obs|Set-Content -LiteralPath (Join-Path $dir 'cliente_lider.txt') -Encoding UTF8
                D @('rm','-f',$observador) -Tolerar
                Apagar 'lider'
            }
        }
    }
    if (!$SoloLaboratorio) {
        $carpeta=Join-Path (Split-Path $PSScriptRoot -Parent) 'proyecto'
        if (!(Test-Path (Join-Path $carpeta 'docker-compose.yml'))) { throw 'Falta la carpeta proyecto junto a semana16' }
        $env:PUERTO_HTTP=[string](Puerto)
        do { $env:PUERTO_RABBIT=[string](Puerto) } while ($env:PUERTO_HTTP -eq $env:PUERTO_RABBIT)
        $env:ARRIENDO='3'; $env:TRABAJO_SEG='5'; $env:ACK_DEMORA='15'; $env:PAUSA_CONFIRMAR='0'
        Stack 'proyecto' $carpeta ''
        try {
            Caso '07_arranque_proyecto' 'Servicios independientes registrados; dos consumidores y dos APIs.' {
                C @('up','-d','--build','--wait','--wait-timeout','240','--scale','worker=2')
                C @('ps')
                Esperar { try { $x=JSON (Pyro @('nombres') -Capturar); $null -ne $x } catch { $false } } 60 'registro de tres objetos'
                Foto 'nombres-proyecto' (JSON (Pyro @('nombres') -Capturar))
                $replicas=@(1..8 | ForEach-Object { (HTTP '/salud').replica } | Sort-Object -Unique)
                Afirmar ($replicas.Count -eq 2) 'Nginx balancea dos APIs'
                $ws=@((C @('ps','-q','worker') -Capturar) -split '[\r\n]+' | Where-Object { $_ -match '^[0-9a-f]+$' })
                Afirmar ($ws.Count -eq 2) 'dos workers activos'
            }
            $rama='/repos/proyecto/ramas/main'
            Caso '08_rest_grpc' 'Push, historial, rama, idempotencia y conflicto siguen funcionando.' {
                $h=(HTTP $rama).head
                $p=Push 'push16' $h 'semana16'
                Afirmar ($p.head -gt $h) 'push avanzó'
                $r=Push 'push16' $h 'semana16'
                Afirmar ($r.duplicado -and $r.head -eq $p.head) 'ID repetido no crea otra revisión'
                Rechazo "$rama/commits" @{id_solicitud='conflicto16';base=$h;mensaje='viejo'} @(409)
                $r=HTTP '/repos/proyecto/ramas' POST @{id_solicitud='rama16';nueva='dev';origen='main'}
                Afirmar ($r.head -eq $p.head) 'rama dev nace desde main'
                Foto 'historial-regresion' (HTTP "$rama/historial")
            }
            Caso '09_objetos_referencia' 'Repositorio remoto llama a Validador; cambio confirma, conflicto cancela y referencias se liberan.' {
                Pyro @('ciclo')
                $s=GuardarLogs 'objetos-proyecto'
                Afirmar ($s -match 'validaci.n remota proyecto/main OK mensaje=cambio remoto: contenido') 'validación en nodo separado'
            }
            Caso '10_concurrencia' 'Dos clientes independientes parten de la misma base; uno gana y otro recibe conflicto.' {
                $h=(HTTP $rama).head
                $a="$script:stack-a"; $b="$script:stack-b"
                try {
                    $inicio=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()+12
                    C @('run','-d','--no-deps','--name',$a,'cliente_pyro','competir','--id','cliente-a','--base',"$h",'--inicio',"$inicio")
                    C @('run','-d','--no-deps','--name',$b,'cliente_pyro','competir','--id','cliente-b','--base',"$h",'--inicio',"$inicio")
                    Esperar { (D @('inspect','-f','{{.State.Status}}',$a) -Capturar).Trim() -eq 'exited' -and (D @('inspect','-f','{{.State.Status}}',$b) -Capturar).Trim() -eq 'exited' } 60 'clientes terminados'
                    $ra=JSON (D @('logs',$a) -Capturar); $rb=JSON (D @('logs',$b) -Capturar)
                    Foto 'competencia' @($ra,$rb)
                    Afirmar (((@($ra.resultado,$rb.resultado)|Sort-Object) -join ',') -eq 'ACEPTADO,CONFLICTO') 'exactamente un ganador'
                    Afirmar ((HTTP $rama).head -gt $h) 'HEAD avanzó'
                    $hist=HTTP "$rama/historial"
                    Afirmar (@($hist.revisiones | Where-Object { $_.mensaje -in @('cliente-a','cliente-b') }).Count -eq 1) 'solo una revisión concurrente'
                } finally { D @('rm','-f',$a,$b) -Tolerar }
            }
            Caso '11_token_cerca' 'El token viejo no modifica HEAD; dos ramas pueden tener permisos simultáneos.' {
                $x=JSON (Pyro @('cerca') -Capturar)
                Foto 'cerca-proyecto' $x
                Afirmar ($x.rechazo -eq 'TOKEN_OBSOLETO' -and $x.token_nuevo -gt $x.token_viejo) 'cerca real'
            }
            Caso '12_caida_coordinacion' 'Lecturas siguen, escrituras fallan temporalmente y token crece al recuperar.' {
                $h=(HTTP $rama).head
                $pre=ProyectoEstado; Foto 'coord-proyecto-antes' $pre
                try {
                    C @('kill','coordinacion')
                    Afirmar ((HTTP $rama).head -eq $h) 'lecturas siguen'
                    Rechazo "$rama/commits" @{id_solicitud='recuperar16';base=$h;mensaje='recuperado'} @(503,504)
                    Afirmar ((HTTP $rama).head -eq $h) 'sin modificación durante caída'
                } finally { C @('start','coordinacion') }
                Esperar { try { $e=ProyectoEstado; !$e.recuperando -and $null -ne $e.token } catch { $false } } 90 'coordinador registrado y arriendo anterior vencido'
                $r=Push 'recuperar16' $h 'recuperado'
                $post=ProyectoEstado; Foto 'coord-proyecto-despues' $post
                Afirmar ($r.head -gt $h -and $post.token -gt $pre.token) 'recuperó escritura y token monotónico'
            }
            Caso '13_caida_validador' 'Sin Validador remoto no hay push; vuelve al reiniciar.' {
                $h=(HTTP $rama).head
                try {
                    C @('kill','validador')
                    Rechazo "$rama/commits" @{id_solicitud='validar16';base=$h;mensaje='validado'} @(503,504)
                    Afirmar ((HTTP $rama).head -eq $h) 'sin efecto sin validación'
                } finally { C @('start','validador') }
                Esperar { try { $p=Push 'validar16' $h 'validado'; $p.head -gt $h } catch { $false } } 90 'push validado después del reinicio'
            }
            Caso '14_cola_dos_workers' 'Dos tareas durables llegan a consumidores distintos y se completan.' {
                foreach ($id in @('cola16a','cola16b')) { $null=HTTP "$rama/publicaciones" POST @{id_solicitud=$id;mensaje=$id} }
                Esperar { (HTTP '/tareas/cola16a').estado -eq 'COMPLETADA' -and (HTTP '/tareas/cola16b').estado -eq 'COMPLETADA' } 120 'dos tareas completadas'
                $s=GuardarLogs 'cola-proyecto'
                $lineas=@($s -split '[\r\n]+' | Where-Object { $_ -match 'procesando id=cola16[ab]' })
                $consumidores=@($lineas | ForEach-Object { ($_ -split '\|')[0].Trim() } | Sort-Object -Unique)
                Afirmar ($consumidores.Count -ge 2) 'dos consumidores distintos'
            }
            Caso '15_reentrega' 'Caída de worker después de persistir y antes de ACK; otro reentrega sin duplicar.' {
                $null=HTTP "$rama/publicaciones" POST @{id_solicitud='falla16';mensaje='falla16'}
                Esperar { (HTTP '/tareas/falla16').estado -eq 'COMPLETADA' } 90 'resultado persistido'
                $ws=@((C @('ps','-q','worker') -Capturar) -split '[\r\n]+' | Where-Object { $_ -match '^[0-9a-f]+$' })
                $victima=$null
                foreach ($w in $ws) {
                    $s=D @('logs',$w) -Capturar
                    if ($s -match 'resultado persistido id=falla16' -and $s -notmatch 'ACK id=falla16') { $victima=$w; break }
                }
                Afirmar ($null -ne $victima) 'worker aún sin ACK'
                try {
                    D @('kill',$victima)
                    Esperar { $s=C @('logs','--no-color','worker') -Capturar; $s -match 'id=falla16 reentregado=True' -and $s -match 'id=falla16 head=\d+ duplicado=True' -and $s -match 'ACK id=falla16' } 120 'reentrega y ACK'
                    $hist=HTTP "$rama/historial"
                    Afirmar (@($hist.revisiones|Where-Object mensaje -eq 'falla16').Count -eq 1) 'una sola revisión'
                } finally { D @('start',$victima) -Tolerar }
            }
            Caso '16_transacciones_regresion' 'La validación distribuida de semana15 conserva 2PC y Saga.' {
                $h=(HTTP $rama).head
                C @('run','--rm','--no-deps','-T','coordinador','2pc','--id','tx16','--revision',"$h")
                C @('run','--rm','--no-deps','-T','coordinador','saga','--id','saga16','--revision',"$h")
                $e=JSON (C @('exec','-T','grpc','python','ver.py','--una','--json') -Capturar)
                Foto 'transacciones-proyecto' $e
                Afirmar ($e.coinciden) 'efectos de repositorio y validador coinciden'
            }
            Caso '17_reinicio_nombres' 'Objetos vuelven a registrarse después de reiniciar el servicio de nombres.' {
                try { C @('kill','nombres'); Start-Sleep -Seconds 3 } finally { C @('start','nombres') }
                Esperar { try { $null=Pyro @('nombres') -Capturar; $true } catch { $false } } 90 'registros restaurados'
                $h=(HTTP $rama).head
                $r=Push 'ns16' $h 'nombres recuperado'
                Afirmar ($r.head -gt $h) 'operación completa después de recuperar nombres'
            }
        } finally { Apagar 'proyecto' }
    }
} catch {
    Log "ERROR GENERAL: $_"
    $casos.Add([pscustomobject]@{caso='inicio_o_infraestructura';resultado='FALLO';detalle="$_"})
} finally {
    foreach ($v in $variables) { [Environment]::SetEnvironmentVariable($v,$previas[$v],'Process') }
    $casos | Export-Csv -NoTypeInformation -Encoding UTF8 -Path (Join-Path $dir 'resumen.csv')
    $medidas | Export-Csv -NoTypeInformation -Encoding UTF8 -Path (Join-Path $dir 'contador.csv')
    $lideres | Export-Csv -NoTypeInformation -Encoding UTF8 -Path (Join-Path $dir 'lider.csv')
    $ok=@($casos | Where-Object resultado -eq 'OK').Count
    $fallos=@($casos | Where-Object resultado -eq 'FALLO').Count
    $informe=@('# Observaciones de la ejecución',"Fecha: $(Get-Date -Format o)","Casos correctos: $ok; fallidos: $fallos",'','## Contador')
    $informe += ($medidas | ForEach-Object { "- $($_.corrida): valor $($_.valor)/$($_.esperado); aceptadas $($_.aceptadas), rechazadas $($_.rechazadas), vencidos $($_.vencidos); token final $($_.token_final)." })
    foreach ($c in @('c2','c3','c4','c5')) {
        $archivo=Join-Path $dir "$c.logs.txt"
        if (Test-Path $archivo) {
            $informe += @('',"## Registros de $c")
            $informe += (Get-Content $archivo | Where-Object { $_ -match 'OJO|CONGELO|despierto|ARRIENDO VENCIDO|RECHAZADA|NO RESPONDE|último token anotado' } | Select-Object -First 12 | ForEach-Object { '    '+$_ })
        }
    }
    $informe += @('','## Líder','Duraciones desde la acción hasta observar el nuevo líder.')
    $informe += ($lideres | ForEach-Object { "- $($_.evento): líder $($_.lider), $($_.segundos_hasta_observar) s." })
    if (Test-Path (Join-Path $dir 'cliente_lider.txt')) {
        $informe += @('','## Ventanas medidas por el cliente')
        $informe += (Get-Content (Join-Path $dir 'cliente_lider.txt') | Where-Object { $_ -match 's sin l.der' })
    }
    $archivo=Join-Path $dir 'lider.logs.txt'
    if (Test-Path $archivo) {
        $informe += @('','## Elecciones y registro')
        $informe += (Get-Content $archivo | Where-Object { $_ -match 'ELECCION|SOY EL L.DER|me registro otra vez|servidor de nombres NO RESPONDE' } | Select-Object -First 25 | ForEach-Object { '    '+$_ })
    }
    $informe += @('','## Casos')
    $informe += ($casos | ForEach-Object { "- $($_.caso): $($_.resultado) - $($_.detalle)" })
    $informe | Set-Content -Path (Join-Path $dir 'observaciones_ejecucion.md') -Encoding UTF8
    Log "Resultado: $ok OK, $fallos FALLO. Evidencias: $dir"
}
if ($fallos -gt 0) { exit 1 }
exit 0
