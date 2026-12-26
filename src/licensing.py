"""
Modulo de Licenciamento por Chave de Ativacao — Copiloto de Campo GRO NR-1.

Permite distribuir um UNICO executavel (FGS_GRO_NR1.exe) para todos os planos,
liberando recursos conforme a Chave de Ativacao do cliente:
  - ESSENCIAL     (1 usuario, NR-1 + PDF + PWA, sem SGG / Outras NRs)
  - PROFISSIONAL  (ate 5 usuarios, SGG + Outras NRs + Dashboard + Auditoria)
  - PLUS          (ate 15 usuarios, tudo + Exportacao em lote + SLA prioritario)

Uso CLI para o desenvolvedor gerar chaves para novos clientes:
  python -m src.licensing --plan PROFISSIONAL --client "FGS Engenharia"
"""

import argparse
import hashlib
import hmac
import re
import secrets
from datetime import datetime
from typing import Any, Dict, Tuple

# Segredo de assinatura para validacao offline da estrutura da chave
# (complementado pela validacao online em public.tenants no Supabase)
_LICENSE_SALT = "GRO-NR1-WL-KEY-2026-V1"

PLAN_CODES = {
    "ESS": "ESSENCIAL",
    "PRO": "PROFISSIONAL",
    "PLS": "PLUS",
}
CODE_BY_PLAN = {v: k for k, v in PLAN_CODES.items()}

PLAN_SPECS: Dict[str, Dict[str, Any]] = {
    "AVALIACAO": {
        "label": "Avaliação / Piloto (Profissional)",
        "max_users": 5,
        "storage_gb": 10,
        "features": {
            "nr1_core": True,
            "pwa_cloud": True,
            "sgg_import": True,
            "extra_nrs": True,
            "dashboard": True,
            "batch_export": False,
        },
    },
    "ESSENCIAL": {
        "label": "Essencial (Autônomo)",
        "max_users": 1,
        "storage_gb": 2,
        "features": {
            "nr1_core": True,
            "pwa_cloud": True,
            "sgg_import": False,
            "extra_nrs": False,
            "dashboard": False,
            "batch_export": False,
        },
    },
    "PROFISSIONAL": {
        "label": "Profissional (Consultoria)",
        "max_users": 5,
        "storage_gb": 10,
        "features": {
            "nr1_core": True,
            "pwa_cloud": True,
            "sgg_import": True,
            "extra_nrs": True,
            "dashboard": True,
            "batch_export": False,
        },
    },
    "PLUS": {
        "label": "Consultoria Plus (Escala)",
        "max_users": 15,
        "storage_gb": 30,
        "features": {
            "nr1_core": True,
            "pwa_cloud": True,
            "sgg_import": True,
            "extra_nrs": True,
            "dashboard": True,
            "batch_export": True,
        },
    },
}

_KEY_REGEX = re.compile(r"^GRO-(ESS|PRO|PLS)-(\d{4})-([A-Z0-9]{6})-([A-Z0-9]{4})$")


def _compute_checksum(plan_code: str, year: str, serial: str) -> str:
    payload = f"{plan_code}:{year}:{serial}".encode("utf-8")
    digest = hmac.new(_LICENSE_SALT.encode("utf-8"), payload, hashlib.sha256).hexdigest().upper()
    return digest[:4]


def generate_license_key(plan_tier: str, year: int = 0) -> str:
    """Gera uma chave assinada no formato GRO-<PLAN>-<ANO>-<SERIAL6>-<CHK4>."""
    norm = (plan_tier or "").strip().upper()
    if norm not in CODE_BY_PLAN:
        raise ValueError(f"Plano inválido: '{plan_tier}'. Use ESSENCIAL, PROFISSIONAL ou PLUS.")
    plan_code = CODE_BY_PLAN[norm]
    yr = str(year or datetime.now().year)
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    serial = "".join(secrets.choice(alphabet) for _ in range(6))
    chk = _compute_checksum(plan_code, yr, serial)
    return f"GRO-{plan_code}-{yr}-{serial}-{chk}"


def validate_license_key(key: str) -> Tuple[bool, str, str]:
    """
    Valida uma chave de ativacao.
    Retorna (valida, plan_tier, mensagem).
    """
    clean = (key or "").strip().upper()
    if not clean:
        return False, "AVALIACAO", "Nenhuma chave informada."
    m = _KEY_REGEX.match(clean)
    if not m:
        return False, "AVALIACAO", "Formato de chave inválido. Esperado: GRO-PRO-2026-XXXXXX-XXXX."
    plan_code, yr, serial, chk = m.groups()
    expected = _compute_checksum(plan_code, yr, serial)
    if not hmac.compare_digest(chk, expected):
        return False, "AVALIACAO", "Chave de ativação inválida (assinatura não confere)."
    plan_tier = PLAN_CODES[plan_code]
    return True, plan_tier, f"Chave válida para o plano {PLAN_SPECS[plan_tier]['label']} (emissão {yr})."


def get_plan_spec(plan_tier: str) -> Dict[str, Any]:
    norm = (plan_tier or "AVALIACAO").strip().upper()
    return PLAN_SPECS.get(norm, PLAN_SPECS["AVALIACAO"])


def has_feature(plan_tier: str, feature_key: str) -> bool:
    spec = get_plan_spec(plan_tier)
    return bool(spec["features"].get(feature_key, False))


def format_plan_summary(plan_tier: str) -> str:
    spec = get_plan_spec(plan_tier)
    f = spec["features"]
    parts = [
        f"Usuários: até {spec['max_users']}",
        f"Nuvem: {spec['storage_gb']} GB",
        f"SGG (.xlsx): {'Sim' if f['sgg_import'] else 'Não'}",
        f"Outras NRs: {'Sim' if f['extra_nrs'] else 'Não'}",
        f"Dashboard: {'Sim' if f['dashboard'] else 'Não'}",
    ]
    return "  |  ".join(parts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Gerador de Chaves de Ativação GRO NR-1")
    parser.add_argument("--plan", required=True, choices=["ESSENCIAL", "PROFISSIONAL", "PLUS"])
    parser.add_argument("--client", default="", help="Nome do cliente (apenas para registro visual)")
    args = parser.parse_args()
    new_key = generate_license_key(args.plan)
    print(f"Cliente : {args.client or '(não informado)'}")
    print(f"Plano   : {args.plan}")
    print(f"Chave   : {new_key}")
    print(f"Resumo  : {format_plan_summary(args.plan)}")
