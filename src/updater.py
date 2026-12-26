"""
Modulo de Verificacao e Atualizacao Automatica 1-Clique — FGS_GRO_NR1.exe.

Consulta GitHub Releases em segundo plano (sem travar a abertura e tolerante a modo offline).
Quando ha uma versao mais nova publicada:
  - Exibe aviso discreto na interface com notas da versao;
  - Baixa o novo FGS_GRO_NR1.exe para %TEMP%;
  - Valida SHA-256 (quando disponivel na release como .sha256 ou no corpo da nota);
  - Substitui o executavel via script temporario apos fechar e reabre automaticamente,
    preservando 100% de dados_locais/ e relatorios_pdf/.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from typing import Any, Callable, Dict, Optional, Tuple
from urllib import request as urlrequest

from src.config import APP_VERSION, GITHUB_REPO

RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
EXPECTED_EXE_NAME = "FGS_GRO_NR1.exe"


def _parse_version(ver: str) -> Tuple[int, ...]:
    cleaned = re.sub(r"^[^0-9]*", "", (ver or "").strip())
    nums = [int(x) for x in re.findall(r"\d+", cleaned)]
    return tuple(nums) if nums else (0,)


def is_newer_version(remote_ver: str, current_ver: str = APP_VERSION) -> bool:
    r = _parse_version(remote_ver)
    c = _parse_version(current_ver)
    max_len = max(len(r), len(c))
    r_pad = r + (0,) * (max_len - len(r))
    c_pad = c + (0,) * (max_len - len(c))
    return r_pad > c_pad


def _extract_sha256_from_text(text: str) -> str:
    m = re.search(r"\b([0-9a-fA-F]{64})\b", text or "")
    return m.group(1).lower() if m else ""


def check_for_updates(current_version: str = APP_VERSION, timeout: int = 8) -> Dict[str, Any]:
    """
    Consulta a ultima Release publicada no GitHub.
    Retorna dict:
      {available, current_version, latest_version, release_notes, download_url, sha256_url, expected_sha256, html_url, error}
    """
    result: Dict[str, Any] = {
        "available": False,
        "current_version": current_version,
        "latest_version": current_version,
        "release_notes": "",
        "download_url": "",
        "sha256_url": "",
        "expected_sha256": "",
        "html_url": f"https://github.com/{GITHUB_REPO}/releases",
        "error": "",
    }
    try:
        req = urlrequest.Request(
            RELEASES_API_URL,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"GRO-NR1-Updater/{current_version}",
            },
        )
        with urlrequest.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        result["error"] = str(exc)
        return result

    tag = (data.get("tag_name") or data.get("name") or "").strip()
    body = (data.get("body") or "").strip()
    html_url = (data.get("html_url") or result["html_url"]).strip()
    assets = data.get("assets") or []

    exe_url = ""
    sha_url = ""
    for a in assets:
        aname = (a.get("name") or "").strip()
        aurl = (a.get("browser_download_url") or "").strip()
        if aname.lower().endswith(".exe") and not exe_url:
            exe_url = aurl
        elif aname.lower().endswith(".sha256") and not sha_url:
            sha_url = aurl

    expected_sha = _extract_sha256_from_text(body)
    if not expected_sha and sha_url:
        try:
            sreq = urlrequest.Request(sha_url, headers={"User-Agent": f"GRO-NR1-Updater/{current_version}"})
            with urlrequest.urlopen(sreq, timeout=timeout) as sresp:
                expected_sha = _extract_sha256_from_text(sresp.read().decode("utf-8", errors="ignore"))
        except Exception:
            expected_sha = ""

    result.update(
        {
            "available": bool(tag and is_newer_version(tag, current_version)),
            "latest_version": tag or current_version,
            "release_notes": body,
            "download_url": exe_url,
            "sha256_url": sha_url,
            "expected_sha256": expected_sha,
            "html_url": html_url,
        }
    )
    return result


def compute_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def download_and_prepare_update(
    download_url: str,
    expected_sha256: str = "",
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> str:
    """Baixa o novo .exe para %TEMP% e valida SHA-256 (se informado). Retorna caminho do arquivo baixado."""
    if not download_url or not download_url.startswith("https://"):
        raise RuntimeError("Link de download inválido ou não HTTPS.")

    tmp_exe = os.path.join(tempfile.gettempdir(), "FGS_GRO_NR1_update.exe")
    if os.path.exists(tmp_exe):
        os.remove(tmp_exe)

    req = urlrequest.Request(download_url, headers={"User-Agent": f"GRO-NR1-Updater/{APP_VERSION}"})
    with urlrequest.urlopen(req, timeout=120) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        with open(tmp_exe, "wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if progress_cb:
                    progress_cb(done, total)

    if os.path.getsize(tmp_exe) < 1_000_000:
        os.remove(tmp_exe)
        raise RuntimeError("Arquivo baixado parece incompleto (menor que 1 MB). Atualização cancelada.")

    if expected_sha256:
        actual = compute_sha256(tmp_exe)
        if actual != expected_sha256.lower():
            os.remove(tmp_exe)
            raise RuntimeError(
                f"Falha de integridade SHA-256! Esperado {expected_sha256[:12]}..., obtido {actual[:12]}.... "
                "Atualização cancelada por segurança."
            )

    return tmp_exe


def apply_update_and_restart(downloaded_exe: str) -> None:
    """
    Substitui o executavel atual via script temporario .bat apos encerrar este processo
    e reabre a nova versao automaticamente. Preserva dados_locais/ e relatorios_pdf/.
    """
    if not getattr(sys, "frozen", False):
        raise RuntimeError("A substituição automática só é executada quando rodando via FGS_GRO_NR1.exe.")

    current_exe = os.path.abspath(sys.executable)
    backup_exe = current_exe + ".bak"
    bat_path = os.path.join(tempfile.gettempdir(), "gro_nr1_apply_update.bat")

    script = (
        "@echo off\r\n"
        "timeout /t 2 /nobreak > nul\r\n"
        f'if exist "{backup_exe}" del /f /q "{backup_exe}"\r\n'
        f'move /y "{current_exe}" "{backup_exe}" > nul\r\n'
        f'move /y "{downloaded_exe}" "{current_exe}" > nul\r\n'
        f'if not exist "{current_exe}" (\r\n'
        f'  move /y "{backup_exe}" "{current_exe}" > nul\r\n'
        ")\r\n"
        f'start "" "{current_exe}"\r\n'
        'del "%~f0"\r\n'
    )
    with open(bat_path, "w", encoding="mbcs") as f:
        f.write(script)

    subprocess.Popen(
        ["cmd.exe", "/c", bat_path],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        close_fds=True,
    )
