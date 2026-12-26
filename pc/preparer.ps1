# Crée sur ce PC un Linux séparé, « agora », réservé aux IA du salon. Voir pc/LISEZMOI.md.
# Sans droits d'administrateur. Ne touche ni à Ubuntu, ni aux fichiers Windows. Peut être relancé.
param([string]$Version = $AgoraVersion)

function Preparer-Agora([string]$Version) {
    $ErrorActionPreference = 'Stop'
    $env:WSL_UTF8 = '1'          # sinon wsl.exe répond en UTF-16
    $nom = 'agora'
    if ($Version -notmatch '^[0-9a-f]{40}$') { throw "Version manquante : copie la ligne complète." }

    function Wsl([string[]]$Arguments, [string]$Echec) {
        & wsl.exe @Arguments
        if ($LASTEXITCODE -ne 0) { throw $Echec }
    }

    # Avant 3.0.3, arrêter un Linux empêchait les autres (Ubuntu) de lancer des programmes Windows.
    Write-Host "1/5 Vérification de WSL"
    $v = [regex]::Match(((& wsl.exe --version) -join "`n"), '\d+\.\d+\.\d+')
    if (-not $v.Success -or [version]$v.Value -lt [version]'3.0.3') {
        throw "WSL est trop ancien. Ferme Ubuntu, lance « wsl --update », puis recommence."
    }

    # WSL s'éteint quand plus rien ne l'utilise depuis Windows : ce programme caché le gardera ouvert.
    $arguments = "--headless wsl.exe -d $nom -u root --cd / --exec sleep infinity"
    $chemin = Join-Path ([Environment]::GetFolderPath('Startup')) 'Agora.lnk'
    $lien = (New-Object -ComObject WScript.Shell).CreateShortcut($chemin)
    $cible = "$env:SystemRoot\System32\conhost.exe"
    if ((Test-Path $chemin) -and ($lien.Arguments -ne $arguments -or $lien.TargetPath -ne $cible)) { throw "Un autre raccourci « Agora » démarre déjà avec Windows : rien n'a été modifié." }

    Write-Host "2/5 Téléchargement du script Linux"
    $url = "https://raw.githubusercontent.com/truongxavier/Atelieria/$Version/pc/preparer.sh"
    $texte = (Invoke-RestMethod -UseBasicParsing -Uri $url) -replace "`r", ''
    if (-not $texte.StartsWith('#!/bin/sh')) { throw "Script Linux illisible." }
    $code = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($texte))
    function Lancer([string]$Etape, [string]$Echec) {
        Wsl @('-d', $nom, '-u', 'root', '--cd', '/', '--exec', 'sh', '-c', "echo $code | base64 -d > /root/preparer.sh && sh /root/preparer.sh $Etape") $Echec
    }

    Write-Host "3/5 Installation du Linux « $nom » (quelques minutes)"
    $presents = @(& wsl.exe --list --quiet | ForEach-Object { $_.Trim() })
    if ($presents -contains $nom) {
        Wsl @('-d', $nom, '-u', 'root', '--cd', '/', '--exec', 'test', '-f', '/etc/agora-ia') "Un Linux « $nom » existe déjà et ne vient pas de ce script : rien n'a été modifié."
        Write-Host "  déjà là, créé par ce script"
    }
    else { Wsl @('--install', '-d', 'Debian', '--name', $nom, '--no-launch') "Installation de Debian refusée." }
    Lancer 'installer' "Réglage du Linux « $nom » échoué."
    Wsl @('--terminate', $nom) "Redémarrage du Linux « $nom » échoué."

    Write-Host "4/5 Vérifications"
    [Convert]::ToBase64String([IO.File]::ReadAllBytes("$env:SystemRoot\System32\hostname.exe")) |
        & wsl.exe -d $nom -u root --cd / --exec sh -c "base64 -di > /root/essai.exe"
    if ($LASTEXITCODE -ne 0) { throw "Envoi du programme d'essai échoué." }
    Lancer 'verifier' "Une vérification a échoué : envoie une photo de cet écran, ne relie pas le PC."

    Write-Host "5/5 Démarrage avec ta session Windows"
    $lien.TargetPath = $cible
    $lien.Arguments = $arguments
    $lien.Save()
    Start-Process -FilePath $lien.TargetPath -ArgumentList $arguments -WindowStyle Hidden

    Write-Host "`nPrêt. Les IA n'ont encore aucun accès : il reste à relier ce Linux au salon." -ForegroundColor Green
}

try { Preparer-Agora $Version } catch { Write-Host "`nArrêt : $($_.Exception.Message)" -ForegroundColor Red }
